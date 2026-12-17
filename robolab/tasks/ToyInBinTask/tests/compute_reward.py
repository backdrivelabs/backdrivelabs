"""Convert RoboLab's `episode_results.jsonl` into a Harbor reward.

RoboLab appends one JSON object per finished episode to

    <robolab>/output/<run>/episode_results.jsonl

with (among others) the fields `env_name`, `episode`, `success` and, when
subtask tracking is on, a partial-credit `score`.

The reward is successes / expected episodes for this task. Episodes that never
finished count as failures.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


def load_rows(path: Path, task: str) -> list[dict]:
    rows = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and row.get("env_name") == task:
            rows.append(row)
    # Keep one row per episode id (a resumed run could repeat one).
    unique = {}
    for row in rows:
        unique[row.get("episode")] = row
    return list(unique.values())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--expected-episodes", type=int, required=True)
    parser.add_argument("--out-dir", type=Path, default=Path("/logs/verifier"))
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    reward_path = args.out_dir / "reward.txt"

    def finish(reward: float, message: str) -> int:
        reward = min(max(float(reward), 0.0), 1.0)
        reward_path.write_text(f"{reward:.6f}\n")
        print(f"[compute_reward] {message} -> reward={reward:.6f}")
        return 0

    if not args.results.is_file():
        return finish(0.0, f"{args.results} not found (no episode finished)")

    rows = load_rows(args.results, args.task)
    if not rows:
        return finish(0.0, f"no episodes recorded for {args.task}")

    expected = max(args.expected_episodes, len(rows))
    successes = sum(1 for row in rows if row.get("success") is True)
    scores = [float(row["score"]) for row in rows if isinstance(row.get("score"), (int, float))]

    summary = {
        "task": args.task,
        "episodes_completed": len(rows),
        "episodes_expected": expected,
        "successes": successes,
        "success_rate": successes / expected,
        "mean_subtask_score": (sum(scores) / expected) if scores else None,
    }
    (args.out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (args.out_dir / "episode_results.jsonl").write_text(
        "".join(json.dumps(row, default=str) + "\n" for row in rows)
    )
    return finish(successes / expected, f"{successes}/{expected} episodes succeeded")


if __name__ == "__main__":
    sys.exit(main())
