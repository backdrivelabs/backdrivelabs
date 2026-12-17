# RoboDojo: `fasten_screws`

Write a robot control policy that solves the RoboDojo manipulation task `fasten_screws` in simulation.

**Task given to the robot:** Screw each nut onto the bolt of the same color.

- Capability dimension: precision
- Robot: two ARX X5 arms (6 joints each) with parallel grippers
- Episode limit: 1900 control steps
- Evaluation: 50 episodes with seed-controlled layouts

## Task details

This is RoboDojo's own description of the task. Its scoring rubric gives partial credit; an episode counts as a success only at the full score.

### Description

Identify the colors of the nuts and fixed bolts, and install each nut on the bolt of the same color. First seat the nut correctly on the threads, then screw it down while keeping it upright and aligned with the bolt. For each pair, screw the nut down until the top of the bolt’s bounding box is more than 9 mm above the bottom of the nut’s bounding box. Prevent it from tilting, falling off, or merely resting on the top of the bolt. Check that every color pairing is correct and every nut is securely seated, and complete any unfinished installation. Fully open both grippers and return both arms to their initial poses.

### Scoring

- 0: No nut is fastened onto its matching bolt.
- 20: Any one nut is upright, aligned with its matching bolt, rotated onto the bolt to the required depth, and the gripper is open.
- 50: Any two matching nut-bolt pairs are fastened correctly.
- 100: All three nut-bolt pairs are fastened, the gripper is open, and the robot returns to origin.

## What you have

You are in a container with the RoboDojo simulator (Isaac Sim 5.1, IsaacLab, CuRobo) at `/workspace/RoboDojo`, a GPU, and the `RoboDojo` conda environment already active.

- `task/RoboDojo/tasks/fasten_screws.py` and `task/RoboDojo/config/fasten_screws.yml` define the scene and the success check. Read them, but do not modify them.
- `XPolicyLab/policy/agent_policy/` is your policy. It starts as a copy of the zero-action `demo_policy`.
- The RoboDojo documentation is at https://robodojo-benchmark.com/doc/.

## What to do

Implement the class `Model` in `/workspace/RoboDojo/XPolicyLab/policy/agent_policy/model.py`. You may add other files to that directory and install extra Python packages into the `RoboDojo` conda environment.

`Model` subclasses `XPolicyLab.model_template.ModelTemplate` and is driven like this for every episode:

1. `reset()` is called once.
2. `update_obs(obs)` is called with the latest observation.
3. `get_action()` must return an action chunk: a list of one or more action dicts, executed in order. A fresh observation is passed to `update_obs` between the steps of a chunk.
4. Steps 2 and 3 repeat until the task succeeds or the step limit is reached.

`update_obs_batch(obs_list)` and `get_action_batch(env_idx_list)` are the batched equivalents. Keep them working.

### Observation

`obs` is a nested dict:

- `obs["instruction"]`: the language instruction for this episode. It can differ between episodes, so read it rather than hard-coding it.
- `obs["vision"][<camera>]["color"]`: an RGB image of shape `(H, W, 3)`, already decoded. Cameras: `cam_head`, `cam_left_wrist`, `cam_right_wrist`.
- `obs["state"]`: for each arm (`left_`, `right_`), `<arm>_arm_joint_state` (6 values), `<arm>_ee_joint_state` (1 value, the gripper), and `<arm>_ee_pose` (7 values).

All poses are `[x, y, z, qw, qx, qy, qz]`.

### Action

The evaluation uses end-effector control (`action_type = "ee"`). Each action dict must contain exactly these keys, as 1-D float arrays:

- `left_ee_pose`, `right_ee_pose`: target pose, 7 values, with a non-zero quaternion.
- `left_ee_joint_state`, `right_ee_joint_state`: target gripper opening, 1 value.

Do not hard-code these names or sizes if you can avoid it. `get_robot_state_schema(action_type, robot_action_dim_info)` from `XPolicyLab.utils.process_data` returns the exact keys and widths, as the scaffold `model.py` shows.

## Trying your policy

From `/workspace/RoboDojo`:

```bash
bash scripts/robodojo.sh eval \
  --policy-dir XPolicyLab/policy/agent_policy \
  --task fasten_screws \
  --ckpt agent \
  --policy-env RoboDojo \
  --eval-num 1
```

This starts your policy server and the simulator, runs one episode, and writes `_result.json` (plus videos) under `eval_result/RoboDojo/fasten_screws/agent_policy/`. The first run is slow while Isaac Sim warms its caches.

## How you are scored

After you finish, the same evaluation is run for 50 episodes with seed 0. Your reward is the success rate, between 0 and 1.

- Only `model.py` and the files you add next to it are kept. `deploy.py`, `deploy.yml` and the launch scripts in `agent_policy/` are replaced with the originals before scoring.
- If any file under `env/`, `env_cfg/`, `task/`, `src/`, `scripts/` or `utils/` has been changed, the reward is 0.
