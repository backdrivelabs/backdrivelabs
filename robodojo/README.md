# RoboDojo for Harbor

Published on Harbor Hub as [`backdrivelabs/robodojo`](https://hub.harborframework.com/datasets/backdrivelabs/robodojo).

[RoboDojo](https://github.com/RoboDojo-Benchmark/RoboDojo) is a sim-and-real benchmark for robot manipulation policies, built on Isaac Sim 5.1 and IsaacLab ([paper](https://arxiv.org/abs/2607.04434)). This directory packages its 54 runnable simulation tasks (42 base tasks plus 12 `_random` generalization variants) as [Harbor](https://harborframework.com) tasks.

> **Status: untested.** Everything here was written from the RoboDojo source and the Harbor and XPolicyLab docs, without a GPU machine to run it on. The task format, generator and reward script have been checked locally; the Docker images have never been built and no evaluation has been run end to end. Expect to fix things on first contact. The known gaps are listed at the bottom.

## What a task asks for

Each task puts a coding agent in a container with the simulator and asks it to write a control policy for one manipulation task, for example `stack_bowls`: "Stack the three bowls together."

- **Agent's job:** implement `Model` in `/workspace/RoboDojo/XPolicyLab/policy/agent_policy/model.py`. The model receives camera images, joint states, end-effector poses and a language instruction, and returns end-effector targets for two ARX X5 arms. The agent can run the simulator itself to iterate.
- **Verifier:** runs RoboDojo's own evaluation (`scripts/robodojo.sh eval`) for the task's native episode count (25 or 50) with seed 0, then reads the `_result.json` it produces.
- **Reward:** the success rate, in [0, 1]. Set `ROBODOJO_REWARD_METRIC = "score"` under `[verifier.env]` to use RoboDojo's partial-credit score instead.

## Layout

```text
robodojo/
  generate.py        regenerates tasks/ from a RoboDojo checkout
  tasks.json         index of the generated tasks
  dataset.toml       Harbor dataset manifest (task names and digests)
  template/          files shared by every task (copied into each one)
  base/              shared Docker base image (Dockerfile + build.sh)
  tasks/<task>/      one Harbor task per RoboDojo task
    task.toml
    instruction.md
    environment/Dockerfile
    tests/test.sh              verifier entry point
    tests/compute_reward.py    _result.json -> /logs/verifier/reward.txt
    tests/harness/deploy.py    trusted observation/action relay
    tests/robodojo.sha256      checksums of the simulator source
    tests/task.env             task name and episode count
    solution/solve.sh
```

`tasks/` is generated. Change `template/` or `generate.py` and regenerate rather than editing a task by hand.

## Using it

1. **Build the base image** on a Linux machine with an NVIDIA GPU (driver 570 or newer) and about 300 GB of free disk:

   ```bash
   PUSH=1 bash robodojo/base/build.sh
   ```

   This clones RoboDojo at the pinned commit, builds its upstream simulator image (about an hour), then adds the assets and the `agent_policy` scaffold. The result is tagged `ghcr.io/backdrivelabs/robodojo-base:d419d61`, which every task's `environment/Dockerfile` starts from.

2. **Run a task** against the oracle to check the pipeline (expected reward 0, see below):

   ```bash
   harbor run -p robodojo/tasks/stack_bowls -a oracle
   ```

3. **Publish** to the Harbor registry. `dataset.toml` lists every task with its digest; after regenerating tasks, refresh it with `harbor sync robodojo`. Tasks are published first because Harbor only auto-publishes task folders that sit directly beside `dataset.toml`:

   ```bash
   harbor auth login
   harbor publish robodojo/tasks --public
   harbor publish robodojo --no-tasks --public
   ```

To regenerate the tasks, for example after bumping the pinned commit in `generate.py` and `base/build.sh`:

```bash
python3 robodojo/generate.py --robodojo-root /path/to/RoboDojo
```

The generator only parses the RoboDojo source; it does not import or run it.

## Tasks

| Dimension | Tasks | Episodes each |
| :-- | :-- | :-- |
| Generalization | 12 base + 12 `_random` variants | 25 |
| Memory | 6 | 50 |
| Precision | 8 | 50 |
| Long-horizon | 8 | 50 |
| Open | 8 | 50 |

`tasks.json` lists every task with its instruction, step limit and episode count. Task names in Harbor are `backdrivelabs/robodojo-<task>` with underscores turned into hyphens, for example `backdrivelabs/robodojo-stack-bowls`.

## Known gaps

- **Nothing has been run.** The images are unbuilt and the verifier has not been exercised against a real simulator.
- **No real oracle.** RoboDojo is an eval-only release with no scripted expert, so `solution/solve.sh` installs the zero-action demo policy and scores 0. Point `ROBODOJO_ORACLE_POLICY_DIR` at a working policy to check a task with a known-good solution.
- **The base image is not published.** `ghcr.io/backdrivelabs/robodojo-base:d419d61` does not exist until someone runs `base/build.sh` and pushes it.
- **The policy server is assumed to run in the simulator's conda env.** The upstream Docker image is documented as simulator-only, with the policy server outside the container. Here both run in one container, which relies on the `RoboDojo` env having what XPolicyLab's server needs.
- **Anti-cheating is partial.** The verifier checks the simulator source against checksums and replaces `deploy.py` with a trusted copy, but the agent's policy server runs as root in the same container as the simulator, and the XPolicyLab submodule and installed packages are not checksummed. A separate verifier container would close this.
- **Agents see the evaluation layouts.** The verifier uses seed 0, the same seed the agent can run locally, so a policy can overfit to those layouts.
- **Three tasks have run-time instructions.** `classify_objects_by_language`, `pour_by_language` and `stack_blocks_by_language` build their instruction from the scene, so their `instruction.md` points at `obs["instruction"]` rather than quoting it.
- **Resource numbers are guesses.** `task.toml` asks for 1 GPU, 16 CPUs, 64 GB RAM and 300 GB disk, and budgets about 4 minutes per evaluation episode.

## Credits

RoboDojo and XPolicyLab are the work of their authors and are both pinned by RoboDojo commit `d419d611`. RoboDojo is MIT licensed. The task instructions are taken from the RoboDojo source, and `tests/harness/deploy.py` is adapted from XPolicyLab's `demo_policy`.
