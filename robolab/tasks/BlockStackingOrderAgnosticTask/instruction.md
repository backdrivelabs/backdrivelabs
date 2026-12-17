# RoboLab: `BlockStackingOrderAgnosticTask`

Write a robot control policy that solves the RoboLab manipulation task `BlockStackingOrderAgnosticTask` in simulation.

**Instruction given to the robot:** Stack the blocks into a tower.

- Difficulty: complex
- Skills tested: stacking
- Scene: `colored_blocks.usda`
- Robot: DROID setup, a Franka Panda arm (7 joints) with a Robotiq gripper, controlled with joint positions at 15 Hz
- Episode length: 90 seconds (1350 control steps)
- Evaluation: 10 episodes

## What you have

You are in a container with RoboLab (Isaac Lab 2.2.0, Isaac Sim 5.0) at `/workspace/robolab` and a GPU. Run Python with `isaac-python`, which is Isaac Sim's interpreter.

- `/workspace/robolab/robolab/tasks/benchmark/block_stacking_order_agnostic_task.py` defines the task and its success conditions. Read it, but do not modify it.
- `/workspace/agent_policy/policy.py` is your policy. It starts as a placeholder that holds still.
- `/workspace/harness/` holds the policy server and evaluation runner used for scoring, so you can run the same evaluation yourself.
- RoboLab's own documentation is in `/workspace/robolab/docs/`.

## What to do

Implement the class `Policy` in `/workspace/agent_policy/policy.py`. You may add other files to that directory and install extra Python packages with `isaac-python -m pip install`.

```python
class Policy:
    def __init__(self): ...
    def reset(self): ...                                   # start of every episode
    def infer(self, observation, instruction): ...         # returns actions
```

One `Policy` is created per parallel environment. `infer` is called whenever the previous actions have all been executed.

### Observation

`observation` is a dict of NumPy arrays:

- `exterior_image`: RGB image from the over-the-shoulder camera, `uint8`, shape `(H, W, 3)`.
- `wrist_image`: RGB image from the wrist camera, `uint8`, shape `(H, W, 3)`.
- `joint_position`: the 7 arm joint positions in radians.
- `gripper_position`: 1 value, 0 for open and 1 for closed.
- `ee_pos`, `ee_quat`: end-effector position (3 values) and orientation as a `(w, x, y, z)` quaternion.

`instruction` is the instruction string above.

Your policy sees only this. It gets no object poses or other simulator state.

### Action

`infer` returns a `float32` array of shape `(H, 8)`: one or more actions, executed in order at 15 Hz. Each action is 7 target arm joint positions in radians, followed by a gripper command where a value above 0.5 closes the gripper and anything else opens it.

## Trying your policy

Start your policy server, then run the evaluation from `/workspace/robolab`:

```bash
isaac-python /workspace/harness/serve_policy.py --policy-dir /workspace/agent_policy --port 8765 &

cd /workspace/robolab
isaac-python /workspace/harness/run_eval.py \
  --headless --task BlockStackingOrderAgnosticTask --num-envs 2 \
  --instruction-type default --policy-uri ws://127.0.0.1:8765
```

Results, including videos, are written to `/workspace/robolab/output/<timestamp>_agent_policy/`. Each line of `episode_results.jsonl` there is one episode, with `success` and a partial-credit `score`.

## How you are scored

After you finish, the same evaluation is run for 10 episodes. Your reward is the fraction of episodes that succeed, between 0 and 1.

RoboLab also tracks progress through the task's subtasks and records it as a partial-credit `score` per episode. That score is reported but does not affect your reward. The subtasks are:

```text
stack_any_2_blocks(groups=['red_blue', 'red_green', 'red_yellow', 'blue_green', 'blue_yellow', 'green_yellow'], logical=any) score=0.33; stack_any_3_blocks(groups=['red_blue_green', 'red_blue_yellow', 'red_green_yellow', 'blue_green_yellow'], logical=any) score=0.33; stack_all_4_blocks(groups=['conditions'], logical=all) score=0.34
```

- Only `/workspace/agent_policy/` is used from your work. The scoring run uses its own copies of the harness.
- If any tracked file under `/workspace/robolab/robolab/` has been changed, the reward is 0.
