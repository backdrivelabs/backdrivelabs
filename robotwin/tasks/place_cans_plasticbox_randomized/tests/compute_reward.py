"""Convert a RoboTwin `_result.txt` into a Harbor reward.

RoboTwin writes one result file per completed evaluation run at

    eval_result/<task>/<policy>/<task_config>/<ckpt>/<timestamp>/_result.txt

containing

    Timestamp: 2026-12-17_10-00-00_000000

    Instruction Type: seen

    0.42

The last line is successes / episodes, which becomes the reward. The file is
only written when the run finishes, so a missing file means reward 0.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys


def find_result(root: Path, task: str, policy: str, task_config: str) -> Path | None:
    base = root / "eval_result" / task / policy / task_config
    if not base.is_dir():
        return None
    matches = list(base.rglob("_result.txt"))
    if not matches:
        return None
    return max(matches, key=lambda p: p.stat().st_mtime)


def parse_success_rate(text: str) -> float:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise ValueError("empty result file")
    return float(lines[-1])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--policy", required=True)
    parser.add_argument("--task-config", required=True)
    parser.add_argument("--out-dir", type=Path, default=Path("/logs/verifier"))
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    reward_path = args.out_dir / "reward.txt"

    def finish(reward: float, message: str) -> int:
        reward = min(max(float(reward), 0.0), 1.0)
        reward_path.write_text(f"{reward:.6f}\n")
        print(f"[compute_reward] {message} -> reward={reward:.6f}")
        return 0

    result_path = find_result(args.root, args.task, args.policy, args.task_config)
    if result_path is None:
        return finish(0.0, "no _result.txt (the evaluation did not finish)")

    try:
        success_rate = parse_success_rate(result_path.read_text())
    except (OSError, ValueError) as exc:
        return finish(0.0, f"unreadable {result_path}: {exc}")
    shutil.copyfile(result_path, args.out_dir / "robotwin_result.txt")

    summary = {
        "task": args.task,
        "task_config": args.task_config,
        "result_file": str(result_path),
        "success_rate": success_rate,
    }
    (args.out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return finish(success_rate, f"success_rate={success_rate:.3f}")


if __name__ == "__main__":
    sys.exit(main())
