# RoboLab for Harbor

Published on Harbor Hub as [`backdrivelabs/robolab`](https://hub.harborframework.com/datasets/backdrivelabs/robolab).

[RoboLab](https://github.com/NVlabs/RoboLab) is NVIDIA's simulation benchmark for generalist robot manipulation policies, built on Isaac Lab ([paper](https://arxiv.org/abs/2604.09860)). This directory packages its 120 benchmark tasks (RoboLab-120) as [Harbor](https://harborframework.com) tasks.

> **Status: untested.** Everything here was written from the RoboLab source and docs and the Harbor docs, without a GPU machine to run it on. The task format, generator and reward script have been checked locally; the Docker image has never been built, and the policy server, client and runner in `template/tests/harness/` have only been syntax-checked. Expect to fix things on first contact. The known gaps are listed at the bottom.

## What a task asks for

Each task puts a coding agent in a container with the simulator and asks it to write a control policy for one tabletop manipulation task, for example `BananaInBowlTask`: "Pick up the banana and place it in the bowl."

- **Agent's job:** implement `Policy` in `/workspace/agent_policy/policy.py`. It receives two camera images, the arm's joint positions, the gripper state, the end-effector pose and the language instruction, and returns joint-position targets for a Franka arm plus a gripper command (RoboLab's default DROID setup). The agent can run the simulator itself to iterate.
- **Verifier:** starts the policy in its own process, runs RoboLab's evaluation loop against it for 10 episodes (10 parallel environments, the count RoboLab's quick start uses), and reads the `episode_results.jsonl` it produces.
- **Reward:** the fraction of episodes that succeed, in [0, 1]. RoboLab's partial-credit subtask score is logged to `summary.json` but not used.

## How the policy is connected

RoboLab expects a policy as an `InferenceClient` class running inside the simulator process, usually forwarding to a model server. Running the agent's code inside the simulator would give it direct access to the environment, so these tasks add a thin layer, in `template/tests/harness/`:

| File | Runs in | What it does |
| :-- | :-- | :-- |
| `serve_policy.py` | Its own process | Loads the agent's `Policy` and serves it over a WebSocket |
| `agent_client.py` | Simulator | A RoboLab `InferenceClient` that relays observations and actions to that server |
| `run_eval.py` | Simulator | Launches Isaac Sim, registers the DROID environments and calls RoboLab's `run_evaluation` |

The wire format is the MsgPack-with-NumPy encoding RoboLab already uses for its other policy servers. The same three files are baked into the image at `/workspace/harness/` so the agent can run the identical evaluation; the verifier uses its own copies from `tests/`.

## Layout

```text
robolab/
  generate.py        regenerates tasks/ from a RoboLab checkout
  tasks.json         index of the generated tasks
  dataset.toml       Harbor dataset manifest (task names and digests)
  template/          files shared by every task (copied into each one)
  base/              shared Docker base image (Dockerfile, build.sh, policy scaffold)
  tasks/<TaskName>/
    task.toml
    instruction.md
    environment/Dockerfile
    tests/test.sh              verifier entry point
    tests/compute_reward.py    episode_results.jsonl -> /logs/verifier/reward.txt
    tests/harness/             policy server, client and runner (see above)
    tests/robolab.sha256       checksums of the RoboLab package
    tests/task.env             task name and episode count
    solution/solve.sh
```

`tasks/` is generated. Change `template/` or `generate.py` and regenerate rather than editing a task by hand.

## Using it

1. **Build the base image** on a Linux machine with an NVIDIA RTX GPU:

   ```bash
   PUSH=1 bash robolab/base/build.sh
   ```

   This starts from `nvcr.io/nvidia/isaac-lab:2.2.0` (as RoboLab's own Dockerfile does), clones RoboLab at the pinned commit with its Git LFS assets, and adds the policy scaffold and harness. The result is tagged `ghcr.io/backdrivelabs/robolab-base:364f1b8`, which every task's `environment/Dockerfile` starts from.

2. **Run a task** against the oracle to check the pipeline (expected reward 0, see below):

   ```bash
   harbor run -p robolab/tasks/BananaInBowlTask -a oracle
   ```

3. **Publish** to the Harbor registry. `dataset.toml` lists every task with its digest; after regenerating tasks, refresh it with `harbor sync robolab`. Tasks are published first because Harbor only auto-publishes task folders that sit directly beside `dataset.toml`:

   ```bash
   harbor auth login
   harbor publish robolab/tasks --public
   harbor publish robolab --no-tasks --public
   ```

To regenerate the tasks, for example after bumping the pinned commit in `generate.py`, `base/build.sh` and `base/Dockerfile`:

```bash
python3 robolab/generate.py --robolab-root /path/to/RoboLab
```

`--num-envs` and `--num-runs` set the episode count (episodes = envs x runs). The generator only reads the RoboLab checkout; it does not import or run it.

## Tasks

| Difficulty | Tasks |
| :-- | :-- |
| Simple | 64 |
| Moderate | 39 |
| Complex | 17 |

`tasks.json` lists every task with its instruction, difficulty, skill attributes, scene and episode length. Task names in Harbor are `backdrivelabs/robolab-<name>`, with the `Task` suffix dropped and the rest hyphenated, for example `backdrivelabs/robolab-banana-in-bowl`.

## Known gaps

- **Nothing has been run.** The image is unbuilt, and the harness has never talked to a real simulator. The client's handling of RoboLab's reset and multi-environment calls is the part I would check first.
- **No real oracle.** RoboLab is built for policies trained on real-world data and ships no scripted expert, so `solution/solve.sh` leaves the hold-still placeholder in place and scores 0. Point `ROBOLAB_ORACLE_POLICY_DIR` at a working policy to check a task with a known-good solution.
- **The base image is not published.** `ghcr.io/backdrivelabs/robolab-base:364f1b8` does not exist until someone runs `base/build.sh` and pushes it.
- **Episodes may be near-identical.** By default every episode starts from the same object layout, so a deterministic policy will score close to 0 or 1. Set `ROBOLAB_INIT_POSE_NOISE` (for example `"0.1"`) under `[verifier.env]` to randomize starting poses with RoboLab's `--init-pose-noise`.
- **Only the default instruction is used.** Tasks also define `vague` and `specific` phrasings, which these tasks do not evaluate.
- **Anti-cheating is partial.** The verifier checksums the RoboLab package and keeps the agent's policy in a separate process with no simulator state, but that process still runs as root in the same container, and Isaac Lab itself is not checksummed. A separate verifier container would close this.
- **Resource numbers are guesses.** `task.toml` asks for 1 GPU, 16 CPUs, 64 GB RAM and 100 GB disk. RoboLab recommends 48 GB or more of GPU memory; lower `ROBOLAB_NUM_ENVS` and raise `ROBOLAB_NUM_RUNS` on smaller GPUs.

## Credits

RoboLab is the work of its authors at NVIDIA and is released under Apache 2.0. It is pinned here at commit `364f1b88`. Task names, instructions and metadata are taken from its `task_metadata.json`; `run_eval.py` and `agent_client.py` are modeled on its `policies/pi0_family/` runner and client.
