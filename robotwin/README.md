# RoboTwin 2.0 for Harbor

Published on Harbor Hub as [`backdrivelabs/robotwin`](https://hub.harborframework.com/datasets/backdrivelabs/robotwin).

[RoboTwin 2.0](https://github.com/RoboTwin-Platform/RoboTwin) is a bimanual manipulation benchmark built on the SAPIEN simulator ([paper](https://arxiv.org/abs/2506.18088)). This directory packages its 50 tasks as [Harbor](https://harborframework.com) tasks, each in the benchmark's two evaluation settings, for 100 Harbor tasks in total.

> **Status: untested.** Everything here was written from the RoboTwin source and the Harbor and XPolicyLab docs, without a GPU machine to run it on. The task format, generator and reward script have been checked locally; the Docker image has never been built and no evaluation has been run end to end. Expect to fix things on first contact. The known gaps are listed at the bottom.

## What a task asks for

Each task puts a coding agent in a container with the simulator and asks it to write a control policy for one manipulation task, for example `stack_bowls_two`: "Stack the two bowls on top of each other."

- **Agent's job:** implement `Model` in `/workspace/RoboTwin/XPolicyLab/policy/agent_policy/model.py`. The model receives three camera images, joint states, end-effector poses and a per-episode language instruction, and returns joint targets for two 6-joint arms and their grippers. The agent can run the simulator itself to iterate, and can download RoboTwin's demonstration data to train on.
- **Verifier:** runs RoboTwin's own evaluation through the policy's `eval.sh` for 100 episodes with seed 0, then reads the `_result.txt` it produces.
- **Reward:** the success rate, in [0, 1].

The two settings are separate tasks:

| Setting | Directory | RoboTwin config | Scenes | Instructions |
| :-- | :-- | :-- | :-- | :-- |
| Clean | `tasks/<task>/` | `demo_clean` | Plain table and background, fixed lighting | Seen phrasings |
| Randomized | `tasks/<task>_randomized/` | `demo_randomized` | Clutter, random backgrounds and lighting, varying table height | Held-out phrasings |

## Layout

```text
robotwin/
  generate.py        regenerates tasks/ from a RoboTwin checkout
  tasks.json         index of the generated tasks
  dataset.toml       Harbor dataset manifest (task names and digests)
  template/          files shared by every task (copied into each one)
  base/              shared Docker base image (Dockerfile + build.sh)
  tasks/<task>[_randomized]/
    task.toml
    instruction.md
    environment/Dockerfile
    tests/test.sh              verifier entry point
    tests/compute_reward.py    _result.txt -> /logs/verifier/reward.txt
    tests/robotwin.sha256      checksums of the simulator source
    tests/task.env             task name, setting and episode count
    solution/solve.sh
```

`tasks/` is generated. Change `template/` or `generate.py` and regenerate rather than editing a task by hand.

## Using it

1. **Build the base image** on a Linux machine with an NVIDIA GPU:

   ```bash
   PUSH=1 bash robotwin/base/build.sh
   ```

   RoboTwin has no Dockerfile of its own, so `base/Dockerfile` follows its install guide: it clones RoboTwin at the pinned commit, runs its install and asset-download scripts, and adds the `agent_policy` scaffold. The result is tagged `ghcr.io/backdrivelabs/robotwin-base:1170211`, which every task's `environment/Dockerfile` starts from.

2. **Run a task** against the oracle to check the pipeline (expected reward 0, see below):

   ```bash
   harbor run -p robotwin/tasks/stack_bowls_two -a oracle
   ```

3. **Publish** to the Harbor registry. `dataset.toml` lists every task with its digest; after regenerating tasks, refresh it with `harbor sync robotwin`. Tasks are published first because Harbor only auto-publishes task folders that sit directly beside `dataset.toml`:

   ```bash
   harbor auth login
   harbor publish robotwin/tasks --public
   harbor publish robotwin --no-tasks --public
   ```

To regenerate the tasks, for example after bumping the pinned commit in `generate.py`, `base/build.sh` and `base/Dockerfile`:

```bash
python3 robotwin/generate.py --robotwin-root /path/to/RoboTwin
```

`--test-num` changes the number of evaluation episodes (default 100). The generator only reads the RoboTwin checkout; it does not import or run it.

## Tasks

`tasks.json` lists all 100 tasks with their description, setting, step limit and episode count. Task names in Harbor are `backdrivelabs/robotwin-<task>` with underscores turned into hyphens, plus `-randomized` for the randomized setting, for example `backdrivelabs/robotwin-stack-bowls-two-randomized`.

## Known gaps

- **Nothing has been run.** The image is unbuilt and the verifier has not been exercised against a real simulator.
- **The base Dockerfile is my own.** Unlike RoboDojo, RoboTwin ships no Dockerfile, so the CUDA base image, system packages and headless rendering setup are a best guess from its install guide.
- **No real oracle.** RoboTwin's scripted experts plan with privileged simulator state that a policy never sees, so `solution/solve.sh` installs the zero-action demo policy and scores 0. Point `ROBOTWIN_ORACLE_POLICY_DIR` at a working policy to check a task with a known-good solution.
- **The base image is not published.** `ghcr.io/backdrivelabs/robotwin-base:1170211` does not exist until someone runs `base/build.sh` and pushes it.
- **Anti-cheating is partial.** The verifier checksums the simulator source and moves earlier results aside, but the agent's policy server runs as root in the same container as the simulator, so it could still write a result file or read simulator state. A separate verifier container would close this.
- **Agents see the evaluation seeds.** The verifier uses seed 0, the same seed the agent can run locally, so a policy can overfit to those scenes.
- **Action profile is taken from the RoboTwin README.** The verifier passes `arx_x5` as the XPolicyLab action profile, which the README says matches the default `aloha-agilex` layout, and uses joint control. Neither was checked against XPolicyLab's code.
- **Resource numbers are guesses.** `task.toml` asks for 1 GPU, 8 CPUs, 32 GB RAM and 100 GB disk, and the verifier timeout scales with the task's step limit.

## Credits

RoboTwin and XPolicyLab are the work of their authors. RoboTwin is pinned at commit `11702113` and is MIT licensed. The task descriptions and instruction examples are taken from the RoboTwin source.
