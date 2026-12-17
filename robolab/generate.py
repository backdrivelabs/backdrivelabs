#!/usr/bin/env python3
"""Generate Harbor tasks for the RoboLab-120 simulation benchmark.

Reads a RoboLab checkout (https://github.com/NVlabs/RoboLab) and writes one
Harbor task directory per benchmark task into ./tasks/:

    tasks/<TaskName>/
        task.toml
        instruction.md
        environment/Dockerfile
        tests/{test.sh, task.env, compute_reward.py, robolab.sha256,
               harness/{serve_policy.py, agent_client.py, run_eval.py}}
        solution/solve.sh

Task names, instructions, episode lengths and difficulty come from RoboLab's
own robolab/tasks/_metadata/task_metadata.json. The checkout is only read,
never imported or executed.

    python3 robolab/generate.py --robolab-root /path/to/RoboLab
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "template"

# Pinned upstream revision. Keep in sync with base/build.sh and base/Dockerfile.
ROBOLAB_COMMIT = "364f1b8888b6e15f45a87bc918f815cc5ac845ab"
DEFAULT_ORG = "backdrivelabs"
DEFAULT_BASE_IMAGE = "ghcr.io/backdrivelabs/robolab-base:{short}"

# Tracked files the verifier checks for tampering: the RoboLab Python package
# (tasks, success conditions, evaluation loop) and its packaging metadata.
PROTECTED_PATHS = ("robolab", "pyproject.toml")

CONTROL_HZ = 15  # sim dt 1/120 s x decimation 8, from the DROID joint-position registration


def tracked_files(root: Path) -> list[str]:
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "ls-files", "--", *PROTECTED_PATHS],
            check=True, capture_output=True, text=True,
        ).stdout.split("\n")
        files = [f for f in out if f]
    except (OSError, subprocess.CalledProcessError):
        files = []
    if not files:
        for d in PROTECTED_PATHS:
            path = root / d
            if path.is_file():
                files.append(d)
            else:
                files += [str(p.relative_to(root)) for p in path.rglob("*")
                          if p.is_file() and "__pycache__" not in p.parts]
    return sorted(files)


def build_manifest(root: Path) -> str:
    lines = []
    for rel in tracked_files(root):
        digest = hashlib.sha256((root / rel).read_bytes()).hexdigest()
        lines.append(f"{digest}  {rel}")
    return "\n".join(lines) + "\n"


def slug(task_name: str) -> str:
    """BananaInBowlTask -> banana-in-bowl."""
    name = re.sub(r"Task$", "", task_name)
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "-", name)
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def render(text: str, values: dict[str, object]) -> str:
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", str(value))
    return text


def toml_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def sentence(text: str) -> str:
    text = text.strip()
    return text if not text or text.endswith((".", "!", "?")) else text + "."


def subtask_block(meta: dict) -> str:
    subtasks = str(meta.get("subtasks") or "").strip()
    if not subtasks:
        return "This task has no subtask breakdown, so each episode is simply a success or a failure."
    return (
        "RoboLab also tracks progress through the task's subtasks and records it as a partial-credit "
        "`score` per episode. That score is reported but does not affect your reward. The subtasks are:\n\n"
        f"```text\n{subtasks}\n```"
    )


def task_toml(*, org: str, meta: dict, name_slug: str, num_envs: int, num_runs: int,
              episode_s: int, agent_timeout: int, verifier_timeout: int) -> str:
    task = meta["task_name"]
    attributes = [a.strip() for a in str(meta.get("attributes") or "").split(",") if a.strip()]
    keywords = ["robotics", "manipulation", "simulation", "isaac-lab", "robolab", "droid", *attributes]
    return f"""schema_version = "1.4"

[task]
name = {toml_str(f"{org}/robolab-{name_slug}")}
description = {toml_str(f"RoboLab `{task}`: write a robot arm policy that solves the task in Isaac Lab. {sentence(meta['instruction'])}")}
keywords = {json.dumps(keywords)}

[metadata]
benchmark = "RoboLab-120"
robolab_task = {toml_str(task)}
robolab_commit = {toml_str(ROBOLAB_COMMIT)}
task_file = {toml_str("robolab/tasks/" + str(meta.get("filename", "")))}
scene = {toml_str(str(meta.get("scene", "")))}
attributes = {json.dumps(attributes)}
difficulty = {toml_str(str(meta.get("difficulty_label", "")))}
difficulty_score = {int(meta.get("difficulty_score") or 0)}
num_subtasks = {int(meta.get("num_subtasks") or 0)}
episode_seconds = {episode_s}
eval_episodes = {num_envs * num_runs}
robot = "droid"
source = "https://github.com/NVlabs/RoboLab"
paper = "https://arxiv.org/abs/2604.09860"
license = "Apache-2.0"

[agent]
timeout_sec = {agent_timeout}

[verifier]
timeout_sec = {verifier_timeout}

[verifier.env]
ROBOLAB_TASK = {toml_str(task)}
ROBOLAB_NUM_ENVS = {toml_str(str(num_envs))}
ROBOLAB_NUM_RUNS = {toml_str(str(num_runs))}
ROBOLAB_SEED = "0"

[environment]
build_timeout_sec = 3600
cpus = 16
memory_mb = 65536
storage_mb = 102400
gpus = 1
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--robolab-root", type=Path, required=True, help="Path to a RoboLab checkout")
    parser.add_argument("--out", type=Path, default=HERE / "tasks")
    parser.add_argument("--org", default=DEFAULT_ORG, help="Harbor org used in task names")
    parser.add_argument("--base-image", default=DEFAULT_BASE_IMAGE.format(short=ROBOLAB_COMMIT[:7]))
    parser.add_argument("--num-envs", type=int, default=10, help="Parallel environments per run")
    parser.add_argument("--num-runs", type=int, default=1, help="Sequential runs (episodes = num_envs x num_runs)")
    parser.add_argument("--agent-timeout", type=int, default=4 * 3600)
    parser.add_argument("--only", default="", help="Comma-separated task names to generate")
    args = parser.parse_args()

    root = args.robolab_root.resolve()
    metadata_path = root / "robolab" / "tasks" / "_metadata" / "task_metadata.json"
    if not metadata_path.is_file():
        print(f"not a RoboLab checkout: {root}", file=sys.stderr)
        return 1

    try:
        head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                              check=True, capture_output=True, text=True).stdout.strip()
        if head != ROBOLAB_COMMIT:
            print(f"warning: checkout is at {head}, generator is pinned to {ROBOLAB_COMMIT}", file=sys.stderr)
    except (OSError, subprocess.CalledProcessError):
        pass

    tasks = json.loads(metadata_path.read_text())
    # Only the benchmark suite; test tasks and other libraries are skipped.
    tasks = [t for t in tasks if str(t.get("filename", "")).startswith("benchmark/")
             and (root / "robolab" / "tasks" / t["filename"]).is_file()]
    only = {n for n in args.only.split(",") if n}
    if only:
        tasks = [t for t in tasks if t["task_name"] in only]
    manifest = build_manifest(root)

    args.out.mkdir(parents=True, exist_ok=True)
    index, seen_slugs = [], {}
    for meta in sorted(tasks, key=lambda t: t["task_name"]):
        task = meta["task_name"]
        name_slug = slug(task)
        if name_slug in seen_slugs:
            print(f"slug collision: {task} and {seen_slugs[name_slug]} -> {name_slug}", file=sys.stderr)
            return 1
        seen_slugs[name_slug] = task

        episode_s = int(float(meta.get("episode_s") or 60))
        steps = episode_s * CONTROL_HZ
        episodes = args.num_envs * args.num_runs
        # RoboLab reports about 1.4 control steps per second end to end; budget for
        # 1 step per second per run, plus simulator start-up.
        verifier_timeout = max(3600, 1800 + args.num_runs * steps)

        task_dir = args.out / task
        if task_dir.exists():
            shutil.rmtree(task_dir)
        shutil.copytree(TEMPLATE, task_dir)

        values = {
            "task": task,
            "instruction": sentence(meta["instruction"]),
            "difficulty": meta.get("difficulty_label") or "unrated",
            "attributes": meta.get("attributes") or "none listed",
            "scene": meta.get("scene", ""),
            "filename": meta.get("filename", ""),
            "episode_s": episode_s,
            "episode_steps": steps,
            "episodes": episodes,
            "subtask_block": subtask_block(meta),
        }
        instruction = task_dir / "instruction.md"
        instruction.write_text(render(instruction.read_text(), values))

        dockerfile = task_dir / "environment" / "Dockerfile"
        dockerfile.write_text(
            dockerfile.read_text()
            .replace("{base_image}", args.base_image)
            .replace("{robolab_commit_short}", ROBOLAB_COMMIT[:7])
        )

        (task_dir / "task.toml").write_text(task_toml(
            org=args.org, meta=meta, name_slug=name_slug, num_envs=args.num_envs, num_runs=args.num_runs,
            episode_s=episode_s, agent_timeout=args.agent_timeout, verifier_timeout=verifier_timeout,
        ))
        (task_dir / "tests" / "task.env").write_text(
            f"DEFAULT_ROBOLAB_TASK={task}\n"
            f"DEFAULT_ROBOLAB_NUM_ENVS={args.num_envs}\n"
            f"DEFAULT_ROBOLAB_NUM_RUNS={args.num_runs}\n"
        )
        (task_dir / "tests" / "robolab.sha256").write_text(manifest)
        for script in ("tests/test.sh", "solution/solve.sh"):
            (task_dir / script).chmod(0o755)

        index.append({
            "task": task, "harbor_name": f"{args.org}/robolab-{name_slug}",
            "instruction": meta["instruction"], "difficulty": meta.get("difficulty_label"),
            "attributes": meta.get("attributes"), "scene": meta.get("scene"),
            "episode_seconds": episode_s, "episodes": episodes,
        })

    (HERE / "tasks.json").write_text(json.dumps(index, indent=2) + "\n")
    print(f"generated {len(index)} tasks in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
