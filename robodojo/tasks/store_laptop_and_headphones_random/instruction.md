# RoboDojo: `store_laptop_and_headphones_random`

Write a robot control policy that solves the RoboDojo manipulation task `store_laptop_and_headphones_random` in simulation.

**Task given to the robot:** Hang the headphones on the headphone stand, close the laptop, then place it into the vertical laptop stand.

- Capability dimension: generalization
- Robot: two ARX X5 arms (6 joints each) with parallel grippers
- Episode limit: 800 control steps
- Evaluation: 25 episodes with seed-controlled layouts

## Task details

This is RoboDojo's own description of the task. Its scoring rubric gives partial credit; an episode counts as a success only at the full score.

### Description

First hang the headphones on their stand with the headband bridge resting securely on the supporting cradle, then close the laptop and place it upright in the vertical laptop rack. Confirm that the stand actually supports the headphones rather than the headphones merely leaning against it, and that the closed laptop's bottom is fully seated inside its rack. Check whether placing either object has disturbed the other, and correct any tilting or displacement. Ensure that both objects remain stably placed after release, with the headphones securely supported and the laptop standing firmly in its rack, without slipping, rocking, or tipping. Release both objects, fully open both grippers and return both arms to their initial poses. store_laptop_and_headphones_random uses the same description.

### Scoring

- 0: Neither the headphones nor the laptop is stored correctly.
- 20: The headphones are placed on the stand: the headband bridge is close to the support cradle and aligned, with the gripper open.
- 60: The laptop is closed, vertically inserted into the laptop rack, and within the required range, with the gripper open.
- 80: Both the headphones and the laptop are stored correctly (in either order), with the gripper open.
- 100: Both the headphones and laptop conditions are satisfied and the robot returns to origin.

## What you have

You are in a container with the RoboDojo simulator (Isaac Sim 5.1, IsaacLab, CuRobo) at `/workspace/RoboDojo`, a GPU, and the `RoboDojo` conda environment already active.

- `task/RoboDojo/tasks/store_laptop_and_headphones_random.py` and `task/RoboDojo/config/store_laptop_and_headphones_random.yml` define the scene and the success check. Read them, but do not modify them.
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
  --task store_laptop_and_headphones_random \
  --ckpt agent \
  --policy-env RoboDojo \
  --eval-num 1
```

This starts your policy server and the simulator, runs one episode, and writes `_result.json` (plus videos) under `eval_result/RoboDojo/store_laptop_and_headphones_random/agent_policy/`. The first run is slow while Isaac Sim warms its caches.

## How you are scored

After you finish, the same evaluation is run for 25 episodes with seed 0. Your reward is the success rate, between 0 and 1.

- Only `model.py` and the files you add next to it are kept. `deploy.py`, `deploy.yml` and the launch scripts in `agent_policy/` are replaced with the originals before scoring.
- If any file under `env/`, `env_cfg/`, `task/`, `src/`, `scripts/` or `utils/` has been changed, the reward is 0.
