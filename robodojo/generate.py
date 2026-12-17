#!/usr/bin/env python3
"""Generate Harbor tasks for the RoboDojo simulation benchmark.

Reads a RoboDojo checkout (https://github.com/RoboDojo-Benchmark/RoboDojo) and
writes one Harbor task directory per runnable RoboDojo task into ./tasks/:

    tasks/<task>/
        task.toml
        instruction.md
        environment/Dockerfile
        tests/{test.sh, task.env, compute_reward.py, robodojo.sha256, harness/deploy.py}
        solution/solve.sh

The RoboDojo sources are only parsed (with `ast`), never imported or executed.

    python3 robodojo/generate.py --robodojo-root /path/to/RoboDojo
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "template"

# Pinned upstream revision. Keep in sync with base/build.sh.
ROBODOJO_COMMIT = "d419d611ff7c5541be986c43e63420fa70e792c8"
DEFAULT_ORG = "backdrivelabs"
DEFAULT_BASE_IMAGE = "ghcr.io/backdrivelabs/robodojo-base:{short}"

# Directories whose files the verifier checks for tampering.
PROTECTED_DIRS = ("env", "env_cfg", "task", "src", "scripts", "utils")

ROBOT_DESCRIPTIONS = {
    "dual_x5": "two ARX X5 arms (6 joints each) with parallel grippers",
    "dual_x5_and_franka_competition": (
        "two ARX X5 arms (6 joints each) with parallel grippers, which you control, "
        "plus a Franka arm in the scene that the environment controls"
    ),
}
CAMERAS = "`cam_head`, `cam_left_wrist`, `cam_right_wrist`"


# ── Parsing the RoboDojo checkout ────────────────────────────────────────────
def parse_task_yml(path: Path) -> tuple[dict, dict]:
    """Parse task/RoboDojo/config/_task.yml (two-level `key: value` YAML).

    Returns (common, per_task_overrides). A tiny parser is enough for this
    file and avoids a PyYAML dependency.
    """
    common: dict = {}
    tasks: dict = {}
    section = None
    current = None
    for raw in path.read_text().splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        key, _, value = line.strip().partition(":")
        value = value.strip()
        if indent == 0:
            section, current = key, None
        elif section == "common" and indent == 2:
            common[key] = _scalar(value)
        elif section == "tasks" and indent == 2:
            current = key
            tasks[current] = {}
        elif section == "tasks" and indent >= 4 and current is not None:
            tasks[current][key] = _scalar(value)
    return common, tasks


def _scalar(value: str):
    value = value.strip().strip('"').strip("'")
    if value.lower() in ("true", "false"):
        return value.lower() == "true"
    try:
        return int(value)
    except ValueError:
        return value


def parse_dimensions(inventory_py: Path) -> dict[str, str]:
    """Map base task name -> capability dimension from task_inventory.py."""
    tree = ast.parse(inventory_py.read_text())
    for node in ast.walk(tree):
        target = None
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target, value = node.target.id, node.value
        elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            target, value = node.targets[0].id, node.value
        if target == "DIMENSION_TASKS":
            groups = ast.literal_eval(value)
            return {task: dim for dim, tasks in groups.items() for task in tasks}
    raise RuntimeError(f"DIMENSION_TASKS not found in {inventory_py}")


def _literal(node: ast.AST | None):
    try:
        return ast.literal_eval(node) if node is not None else None
    except (ValueError, SyntaxError):
        return None


def parse_task_source(path: Path) -> dict:
    """Pull the instruction text and step limit out of a task module."""
    tree = ast.parse(path.read_text())
    info = {"short": None, "detailed": None, "step_lim": None}

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            tgt = node.targets[0]
            if isinstance(tgt, ast.Attribute) and tgt.attr == "step_lim" and info["step_lim"] is None:
                info["step_lim"] = _literal(node.value)
        if not isinstance(node, ast.FunctionDef):
            continue
        if node.name == "gen_instruction" and info["short"] is None:
            # Usually `templates = ["..."]; return templates`.
            names = {}
            for sub in ast.walk(node):
                if isinstance(sub, ast.Assign) and isinstance(sub.targets[0], ast.Name):
                    names[sub.targets[0].id] = _literal(sub.value)
            for sub in ast.walk(node):
                if isinstance(sub, ast.Return):
                    value = _literal(sub.value)
                    if value is None and isinstance(sub.value, ast.Name):
                        value = names.get(sub.value.id)
                    if isinstance(value, str):
                        value = [value]
                    if isinstance(value, list) and all(isinstance(v, str) for v in value):
                        value = [v for v in value if v.strip()]
                        if value:
                            info["short"] = value
                            break
        if node.name == "gen_detailed_instruction" and info["detailed"] is None:
            for sub in ast.walk(node):
                if isinstance(sub, ast.Return):
                    value = _literal(sub.value)
                    if isinstance(value, str) and value.strip():
                        info["detailed"] = value
                        break
    return info


def tracked_files(root: Path) -> list[str]:
    """Files under PROTECTED_DIRS, preferring git's view of the checkout."""
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "ls-files", "--", *PROTECTED_DIRS],
            check=True, capture_output=True, text=True,
        ).stdout.split("\n")
        files = [f for f in out if f]
    except (OSError, subprocess.CalledProcessError):
        files = []
    if not files:
        for d in PROTECTED_DIRS:
            files += [
                str(p.relative_to(root))
                for p in (root / d).rglob("*")
                if p.is_file() and "__pycache__" not in p.parts
            ]
    return sorted(files)


def build_manifest(root: Path) -> str:
    lines = []
    for rel in tracked_files(root):
        digest = hashlib.sha256((root / rel).read_bytes()).hexdigest()
        lines.append(f"{digest}  {rel}")
    return "\n".join(lines) + "\n"


# ── Rendering ────────────────────────────────────────────────────────────────
def slug(task: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", task.lower()).strip("-")


def render(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", str(value))
    return text


def toml_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def detailed_block(info: dict) -> str:
    if info["detailed"]:
        # Demote the upstream "## Description" / "## Scoring" headings one level.
        body = re.sub(r"^## ", "### ", info["detailed"].strip(), flags=re.M)
        return (
            "## Task details\n\n"
            "This is RoboDojo's own description of the task. Its scoring rubric gives partial credit; "
            "an episode counts as a success only at the full score.\n\n" + body
        )
    return (
        "## Task details\n\n"
        "The instruction for this task is generated per episode from the scene (for example, which object "
        "to move depends on the layout), so the exact wording is only known at run time. Read it from "
        "`obs[\"instruction\"]`, and see `gen_instruction` / `gen_detailed_instruction` in the task file "
        "for the templates and the scoring rubric."
    )


def task_toml(*, org: str, task: str, dimension: str, variant: str, short: str, cfg: dict,
              step_lim, agent_timeout: int, verifier_timeout: int) -> str:
    keywords = ["robotics", "manipulation", "simulation", "isaac-sim", "robodojo", dimension]
    return f"""schema_version = "1.4"

[task]
name = {toml_str(f"{org}/robodojo-{slug(task)}")}
description = {toml_str(f"RoboDojo `{task}`: write a bimanual robot policy that solves the task in Isaac Sim. {short}")}
keywords = {json.dumps(keywords)}

[metadata]
benchmark = "RoboDojo"
robodojo_task = {toml_str(task)}
robodojo_commit = {toml_str(ROBODOJO_COMMIT)}
dimension = {toml_str(dimension)}
variant = {toml_str(variant)}
robot_config = {toml_str(str(cfg["robot_config"]))}
scene_config = {toml_str(str(cfg["scene_config"]))}
data_source = {toml_str(str(cfg["data_source"]))}
step_limit = {step_lim if isinstance(step_lim, int) else 0}
native_eval_episodes = {cfg["eval_nums"]}
source = "https://github.com/RoboDojo-Benchmark/RoboDojo"
paper = "https://arxiv.org/abs/2607.04434"
license = "MIT"

[agent]
timeout_sec = {agent_timeout}

[verifier]
timeout_sec = {verifier_timeout}

[verifier.env]
ROBODOJO_TASK = {toml_str(task)}
ROBODOJO_EVAL_NUM = {toml_str(str(cfg["eval_nums"]))}
ROBODOJO_SEED = "0"
ROBODOJO_REWARD_METRIC = "success_rate"

[environment]
build_timeout_sec = 3600
cpus = 16
memory_mb = 65536
storage_mb = 307200
gpus = 1
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--robodojo-root", type=Path, required=True, help="Path to a RoboDojo checkout")
    parser.add_argument("--out", type=Path, default=HERE / "tasks")
    parser.add_argument("--org", default=DEFAULT_ORG, help="Harbor org used in task names")
    parser.add_argument("--base-image", default=DEFAULT_BASE_IMAGE.format(short=ROBODOJO_COMMIT[:7]))
    parser.add_argument("--agent-timeout", type=int, default=4 * 3600)
    parser.add_argument("--only", default="", help="Comma-separated task names to generate")
    args = parser.parse_args()

    root = args.robodojo_root.resolve()
    cfg_dir = root / "task" / "RoboDojo" / "config"
    src_dir = root / "task" / "RoboDojo" / "tasks"
    if not cfg_dir.is_dir() or not src_dir.is_dir():
        print(f"not a RoboDojo checkout: {root}", file=sys.stderr)
        return 1

    try:
        head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                              check=True, capture_output=True, text=True).stdout.strip()
        if head != ROBODOJO_COMMIT:
            print(f"warning: checkout is at {head}, generator is pinned to {ROBODOJO_COMMIT}", file=sys.stderr)
    except (OSError, subprocess.CalledProcessError):
        pass

    common, overrides = parse_task_yml(cfg_dir / "_task.yml")
    dimensions = parse_dimensions(root / "scripts" / "internal" / "task_inventory.py")
    manifest = build_manifest(root)

    # A task is runnable when it has both a config and a module of the same name.
    names = sorted(p.stem for p in cfg_dir.glob("*.yml")
                   if not p.stem.startswith("_") and (src_dir / f"{p.stem}.py").is_file())
    only = {n for n in args.only.split(",") if n}
    if only:
        names = [n for n in names if n in only]

    args.out.mkdir(parents=True, exist_ok=True)
    index = []
    for task in names:
        cfg = {**common, **overrides.get(task, {})}
        base = task[: -len("_random")] if task.endswith("_random") else task
        variant = "random" if task.endswith("_random") else "base"
        dimension = dimensions.get(base) or "unknown"
        info = parse_task_source(src_dir / f"{task}.py")
        short = info["short"][0] if info["short"] else "The instruction is generated per episode; see `obs[\"instruction\"]`."
        if re.search(r"<\w+>", short):
            short += " (placeholders such as `<target>` are filled in per episode)"
        step_lim = info["step_lim"]
        eval_nums = int(cfg["eval_nums"])
        # Budget ~4 minutes per episode plus simulator start-up, with a floor.
        verifier_timeout = max(3600, 1800 + eval_nums * 240)

        task_dir = args.out / task
        if task_dir.exists():
            shutil.rmtree(task_dir)
        shutil.copytree(TEMPLATE, task_dir)

        values = {
            "task": task,
            "short_instruction": short,
            "dimension": dimension,
            "robot_description": ROBOT_DESCRIPTIONS.get(str(cfg["robot_config"]), str(cfg["robot_config"])),
            "step_lim": step_lim if step_lim is not None else "see the task file",
            "eval_nums": eval_nums,
            "cameras": CAMERAS,
            "detailed_block": detailed_block(info),
        }
        instruction = task_dir / "instruction.md"
        instruction.write_text(render(instruction.read_text(), values))

        dockerfile = task_dir / "environment" / "Dockerfile"
        dockerfile.write_text(
            dockerfile.read_text()
            .replace("{base_image}", args.base_image)
            .replace("{robodojo_commit_short}", ROBODOJO_COMMIT[:7])
        )

        (task_dir / "task.toml").write_text(task_toml(
            org=args.org, task=task, dimension=dimension, variant=variant, short=short, cfg=cfg,
            step_lim=step_lim, agent_timeout=args.agent_timeout, verifier_timeout=verifier_timeout,
        ))
        (task_dir / "tests" / "task.env").write_text(
            f"DEFAULT_ROBODOJO_TASK={task}\n"
            f"DEFAULT_ROBODOJO_EVAL_NUM={eval_nums}\n"
            f"ROBODOJO_NATIVE_EVAL_NUM={eval_nums}\n"
        )
        (task_dir / "tests" / "robodojo.sha256").write_text(manifest)
        for script in ("tests/test.sh", "solution/solve.sh"):
            (task_dir / script).chmod(0o755)

        index.append({
            "task": task, "harbor_name": f"{args.org}/robodojo-{slug(task)}", "dimension": dimension,
            "variant": variant, "episodes": eval_nums, "step_limit": step_lim,
            "instruction": short, "static_instruction": bool(info["short"]),
        })

    (HERE / "tasks.json").write_text(json.dumps(index, indent=2) + "\n")
    print(f"generated {len(index)} tasks in {args.out}")
    missing = [t["task"] for t in index if not t["static_instruction"]]
    if missing:
        print(f"instruction generated at run time for: {', '.join(missing)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
