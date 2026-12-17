# RoboTwin 2.0: `blocks_ranking_size` (randomized)

Write a robot control policy that solves the RoboTwin 2.0 bimanual manipulation task `blocks_ranking_size` in simulation.

**Task:** There are three blocks on the table, the color of the blocks is random, move the blocks to the center of the table, and arrange them from largest to smallest, from left to right.

- Setting: `demo_randomized`. Domain-randomized scenes: distractor objects on the table, random background textures, random lighting, varying table height, and instructions drawn from a held-out pool of phrasings.
- Robot: RoboTwin's default `aloha-agilex` embodiment, a dual-arm robot with 6 joints per arm and parallel grippers
- Episode limit: 1200 control steps
- Evaluation: 100 episodes

## Language instructions

Each episode comes with its own instruction, sampled from a pool of paraphrases and filled in with a description of the objects in that scene. Read it from the observation rather than hard-coding it. For example:

- "Place {A}, {B}, and {C} at the table center."
- "Take {A}, {B}, and {C} to the table center."
- "Place {A}, {B}, and {C} in order at the table's center."

In these templates, {A} notifies the large size block, {B} notifies the medium size block, {C} notifies the small size block, {a} notifies the arm to grab large size block, {b} notifies the arm to grab medium size block, {c} notifies the arm to grab small size block.

## What you have

You are in a container with the RoboTwin 2.0 simulator (SAPIEN) at `/workspace/RoboTwin`, a GPU, and the `RoboTwin` conda environment already active.

- `envs/blocks_ranking_size.py` defines the scene and the success check (`check_success`). Read it, but do not modify it.
- `XPolicyLab/policy/agent_policy/` is your policy. It starts as a copy of the zero-action `demo_policy`.
- The RoboTwin documentation is at https://robotwin-platform.github.io/doc/.
- Pre-collected demonstrations for this task can be downloaded with `bash scripts/download_xpolicylab_data.sh blocks_ranking_size` if you want to train on them.

## What to do

Implement the class `Model` in `/workspace/RoboTwin/XPolicyLab/policy/agent_policy/model.py`. You may add other files to that directory and install extra Python packages into the `RoboTwin` conda environment.

`Model` subclasses `XPolicyLab.model_template.ModelTemplate` and is driven like this for every episode:

1. `reset()` is called once.
2. `update_obs(obs)` is called with the latest observation.
3. `get_action()` must return an action chunk: a list of one or more action dicts, executed in order. A fresh observation is passed to `update_obs` between the steps of a chunk.
4. Steps 2 and 3 repeat until the task succeeds or the step limit is reached.

### Observation

`obs` is a nested dict:

- `obs["instruction"]`: the language instruction for this episode.
- `obs["vision"][<camera>]["color"]`: an RGB image, already decoded, 320x240. Cameras: `cam_head`, `cam_left_wrist`, `cam_right_wrist`.
- `obs["state"]`: for each arm (`left_`, `right_`), `<arm>_arm_joint_state` (6 values), `<arm>_ee_joint_state` (1 value, the gripper), `<arm>_ee_pose` and `<arm>_tcp_pose` (7 values each).

### Action

The evaluation uses joint control (`action_type = "joint"`). Each action dict holds 1-D float arrays:

- `left_arm_joint_state`, `right_arm_joint_state`: target joint positions, 6 values each.
- `left_ee_joint_state`, `right_ee_joint_state`: target gripper opening, 1 value each.

To command end-effector poses instead, add `"action_type": "ee"` to the action dict and use `left_ee_pose` and `right_ee_pose` (7 values each) in place of the arm joint keys.

## Trying your policy

From `/workspace/RoboTwin/XPolicyLab/policy/agent_policy`:

```bash
printf '%s\n' --task_config demo_randomized --test_num 3 > /tmp/eval_args.txt
ROBOTWIN_EVAL_ARGS_FILE=/tmp/eval_args.txt \
  bash eval.sh RoboTwin blocks_ranking_size agent arx_x5 joint 0 0 0 RoboTwin RoboTwin
```

This starts your policy server and the simulator, runs three episodes, and writes `_result.txt` (plus videos) under `/workspace/RoboTwin/eval_result/blocks_ranking_size/agent_policy/demo_randomized/`.

## How you are scored

After you finish, the same evaluation is run for 100 episodes with seed 0. Your reward is the success rate, between 0 and 1.

- Only `model.py` and the files you add next to it are kept. `deploy.py`, `deploy.yml` and the launch scripts in `agent_policy/` are replaced with the originals before scoring.
- If any tracked file under `envs/`, `env_cfg/`, `scripts/`, `description/utils/` or `description/task_instruction/` has been changed, the reward is 0.
