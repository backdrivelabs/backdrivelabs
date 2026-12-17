# RoboTwin 2.0: `handover_block` (randomized)

Write a robot control policy that solves the RoboTwin 2.0 bimanual manipulation task `handover_block` in simulation.

**Task:** Use the left arm to grasp the red block on the table, handover it to the right arm and place it on the blue pad.

- Setting: `demo_randomized`. Domain-randomized scenes: distractor objects on the table, random background textures, random lighting, varying table height, and instructions drawn from a held-out pool of phrasings.
- Robot: RoboTwin's default `aloha-agilex` embodiment, a dual-arm robot with 6 joints per arm and parallel grippers
- Episode limit: 800 control steps
- Evaluation: 100 episodes

## Language instructions

Each episode comes with its own instruction, sampled from a pool of paraphrases and filled in with a description of the objects in that scene. Read it from the observation rather than hard-coding it. For example:

- "Grab the red block with the left arm, hand it to the right arm, and put it on the blue pad."
- "Use the left arm to pick up the red block, hand it over to the right, and set it on the blue pad."
- "Grab the red block using the left arm, then transfer it to the right arm and place it on the blue pad."

In these templates, placeholders stand for the objects and arms involved.

## What you have

You are in a container with the RoboTwin 2.0 simulator (SAPIEN) at `/workspace/RoboTwin`, a GPU, and the `RoboTwin` conda environment already active.

- `envs/handover_block.py` defines the scene and the success check (`check_success`). Read it, but do not modify it.
- `XPolicyLab/policy/agent_policy/` is your policy. It starts as a copy of the zero-action `demo_policy`.
- The RoboTwin documentation is at https://robotwin-platform.github.io/doc/.
- Pre-collected demonstrations for this task can be downloaded with `bash scripts/download_xpolicylab_data.sh handover_block` if you want to train on them.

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
  bash eval.sh RoboTwin handover_block agent arx_x5 joint 0 0 0 RoboTwin RoboTwin
```

This starts your policy server and the simulator, runs three episodes, and writes `_result.txt` (plus videos) under `/workspace/RoboTwin/eval_result/handover_block/agent_policy/demo_randomized/`.

## How you are scored

After you finish, the same evaluation is run for 100 episodes with seed 0. Your reward is the success rate, between 0 and 1.

- Only `model.py` and the files you add next to it are kept. `deploy.py`, `deploy.yml` and the launch scripts in `agent_policy/` are replaced with the originals before scoring.
- If any tracked file under `envs/`, `env_cfg/`, `scripts/`, `description/utils/` or `description/task_instruction/` has been changed, the reward is 0.
