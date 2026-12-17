#!/usr/bin/env python3
"""Generate Harbor tasks for the RoboTwin 2.0 simulation benchmark.

Reads a RoboTwin checkout (https://github.com/RoboTwin-Platform/RoboTwin) and
writes two Harbor task directories per RoboTwin task into ./tasks/, one for
each official evaluation setting:

    tasks/<task>/               demo_clean       (no domain randomization)
    tasks/<task>_randomized/    demo_randomized  (clutter, lighting, backgrounds,
                                                  table height, unseen instructions)

Each holds task.toml, instruction.md, environment/Dockerfile,
tests/{test.sh, task.env, compute_reward.py, robotwin.sha256} and
solution/solve.sh.

The RoboTwin checkout is only read, never imported or executed.

    python3 robotwin/generate.py --robotwin-root /path/to/RoboTwin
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
ROBOTWIN_COMMIT = "11702113eb0ef07d57222e2de88770d020b925c5"
DEFAULT_ORG = "backdrivelabs"
DEFAULT_BASE_IMAGE = "ghcr.io/backdrivelabs/robotwin-base:{short}"

# Paths whose tracked files the verifier checks for tampering.
PROTECTED_PATHS = ("envs", "env_cfg", "scripts", "description/utils", "description/task_instruction")

SETTINGS = {
    "demo_clean": {
        "suffix": "",
        "label": "clean",
        "instruction_pool": "seen",
        "description": (
            "Clean scenes: a plain table and background, fixed lighting, and instructions drawn "
            "from the pool of phrasings that also appear in the training data."
        ),
    },
    "demo_randomized": {
        "suffix": "_randomized",
        "label": "randomized",
        "instruction_pool": "unseen",
        "description": (
            "Domain-randomized scenes: distractor objects on the table, random background textures, "
            "random lighting, varying table height, and instructions drawn from a held-out pool of phrasings."
        ),
    },
}


# ── Parsing the RoboTwin checkout ────────────────────────────────────────────
def parse_task_list(path: Path) -> list[str]:
    """Task names from the `tasks:` list in env_cfg/eval/all_tasks.yml."""
    tasks, in_tasks = [], False
    for raw in path.read_text().splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        if not line.startswith((" ", "\t", "-")):
            in_tasks = line.strip() == "tasks:"
            continue
        if in_tasks and line.strip().startswith("-"):
            tasks.append(line.strip()[1:].strip().strip('"').strip("'"))
    return tasks


def parse_flat_int_yaml(path: Path) -> dict[str, int]:
    """`name: 400` pairs from env_cfg/task_config/_eval_step_limit.yml."""
    out = {}
    for raw in path.read_text().splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" in line:
            key, _, value = line.partition(":")
            try:
                out[key.strip()] = int(value.strip())
            except ValueError:
                pass
    return out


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
            files += [
                str(p.relative_to(root))
                for p in (root / d).rglob("*")
                if p.is_file() and "__pycache__" not in p.parts and "curobo" not in p.parts
            ]
    return sorted(files)


def build_manifest(root: Path) -> str:
    lines = []
    for rel in tracked_files(root):
        digest = hashlib.sha256((root / rel).read_bytes()).hexdigest()
        lines.append(f"{digest}  {rel}")
    return "\n".join(lines) + "\n"


# ── Rendering ────────────────────────────────────────────────────────────────
def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def render(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", str(value))
    return text


def toml_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def sentence(text: str) -> str:
    text = text.strip()
    if not text:
        return text
    text = text[0].upper() + text[1:]
    return text if text.endswith((".", "!", "?")) else text + "."


def task_toml(*, org: str, name: str, task: str, task_config: str, label: str, description: str,
              step_lim: int, test_num: int, agent_timeout: int, verifier_timeout: int) -> str:
    keywords = ["robotics", "manipulation", "bimanual", "simulation", "sapien", "robotwin", label]
    return f"""schema_version = "1.4"

[task]
name = {toml_str(f"{org}/robotwin-{slug(name)}")}
description = {toml_str(f"RoboTwin 2.0 `{task}` ({label}): write a bimanual robot policy that solves the task in simulation. {description}")}
keywords = {json.dumps(keywords)}

[metadata]
benchmark = "RoboTwin 2.0"
robotwin_task = {toml_str(task)}
robotwin_task_config = {toml_str(task_config)}
robotwin_commit = {toml_str(ROBOTWIN_COMMIT)}
setting = {toml_str(label)}
embodiment = "aloha-agilex"
step_limit = {step_lim}
eval_episodes = {test_num}
source = "https://github.com/RoboTwin-Platform/RoboTwin"
paper = "https://arxiv.org/abs/2506.18088"
license = "MIT"

[agent]
timeout_sec = {agent_timeout}

[verifier]
timeout_sec = {verifier_timeout}

[verifier.env]
ROBOTWIN_TASK = {toml_str(task)}
ROBOTWIN_TASK_CONFIG = {toml_str(task_config)}
ROBOTWIN_TEST_NUM = {toml_str(str(test_num))}
ROBOTWIN_SEED = "0"
ROBOTWIN_ACTION_TYPE = "joint"

[environment]
build_timeout_sec = 3600
cpus = 8
memory_mb = 32768
storage_mb = 102400
gpus = 1
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--robotwin-root", type=Path, required=True, help="Path to a RoboTwin checkout")
    parser.add_argument("--out", type=Path, default=HERE / "tasks")
    parser.add_argument("--org", default=DEFAULT_ORG, help="Harbor org used in task names")
    parser.add_argument("--base-image", default=DEFAULT_BASE_IMAGE.format(short=ROBOTWIN_COMMIT[:7]))
    parser.add_argument("--test-num", type=int, default=100, help="Evaluation episodes per task")
    parser.add_argument("--agent-timeout", type=int, default=4 * 3600)
    parser.add_argument("--only", default="", help="Comma-separated task names to generate")
    args = parser.parse_args()

    root = args.robotwin_root.resolve()
    if not (root / "envs").is_dir() or not (root / "env_cfg" / "eval" / "all_tasks.yml").is_file():
        print(f"not a RoboTwin checkout: {root}", file=sys.stderr)
        return 1

    try:
        head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                              check=True, capture_output=True, text=True).stdout.strip()
        if head != ROBOTWIN_COMMIT:
            print(f"warning: checkout is at {head}, generator is pinned to {ROBOTWIN_COMMIT}", file=sys.stderr)
    except (OSError, subprocess.CalledProcessError):
        pass

    names = [t for t in parse_task_list(root / "env_cfg" / "eval" / "all_tasks.yml")
             if (root / "envs" / f"{t}.py").is_file()]
    only = {n for n in args.only.split(",") if n}
    if only:
        names = [n for n in names if n in only]
    step_limits = parse_flat_int_yaml(root / "env_cfg" / "task_config" / "_eval_step_limit.yml")
    manifest = build_manifest(root)

    args.out.mkdir(parents=True, exist_ok=True)
    index = []
    for task in names:
        desc = json.loads((root / "description" / "task_instruction" / f"{task}.json").read_text())
        full_description = sentence(desc.get("full_description", task.replace("_", " ")))
        schema = desc.get("schema", "").strip().rstrip(".") or "placeholders stand for the objects and arms involved"
        step_lim = step_limits.get(task, 400)

        for task_config, setting in SETTINGS.items():
            if not (root / "env_cfg" / "task_config" / f"{task_config}.yml").is_file():
                continue
            name = task + setting["suffix"]
            pool = [s for s in desc.get(setting["instruction_pool"], []) if s.strip()]
            examples = "\n".join(f"- \"{s}\"" for s in pool[:3]) or "- (no templates listed for this task)"
            # Each episode also runs the scripted expert first to confirm the scene is
            # solvable, so budget generously: about 2 control steps per second, twice over.
            verifier_timeout = max(3600, 1800 + args.test_num * max(60, step_lim // 4))

            task_dir = args.out / name
            if task_dir.exists():
                shutil.rmtree(task_dir)
            shutil.copytree(TEMPLATE, task_dir)

            values = {
                "task": task,
                "setting": setting["label"],
                "task_config": task_config,
                "setting_description": setting["description"],
                "full_description": full_description,
                "step_lim": step_lim,
                "test_num": args.test_num,
                "instruction_examples": examples,
                "schema": schema,
            }
            instruction = task_dir / "instruction.md"
            instruction.write_text(render(instruction.read_text(), values))

            dockerfile = task_dir / "environment" / "Dockerfile"
            dockerfile.write_text(
                dockerfile.read_text()
                .replace("{base_image}", args.base_image)
                .replace("{robotwin_commit_short}", ROBOTWIN_COMMIT[:7])
            )

            (task_dir / "task.toml").write_text(task_toml(
                org=args.org, name=name, task=task, task_config=task_config, label=setting["label"],
                description=full_description, step_lim=step_lim, test_num=args.test_num,
                agent_timeout=args.agent_timeout, verifier_timeout=verifier_timeout,
            ))
            (task_dir / "tests" / "task.env").write_text(
                f"DEFAULT_ROBOTWIN_TASK={task}\n"
                f"DEFAULT_ROBOTWIN_TASK_CONFIG={task_config}\n"
                f"DEFAULT_ROBOTWIN_TEST_NUM={args.test_num}\n"
            )
            (task_dir / "tests" / "robotwin.sha256").write_text(manifest)
            for script in ("tests/test.sh", "solution/solve.sh"):
                (task_dir / script).chmod(0o755)

            index.append({
                "task": task, "directory": name, "harbor_name": f"{args.org}/robotwin-{slug(name)}",
                "task_config": task_config, "setting": setting["label"], "episodes": args.test_num,
                "step_limit": step_lim, "description": full_description,
            })

    (HERE / "tasks.json").write_text(json.dumps(index, indent=2) + "\n")
    print(f"generated {len(index)} tasks in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
