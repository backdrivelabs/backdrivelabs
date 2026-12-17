"""Convert a RoboDojo `_result.json` into a Harbor reward.

RoboDojo writes one result file per evaluation run at

    eval_result/RoboDojo/<task>/<policy>/<env_cfg>/<seed>_<info>/<run_id>/_result.json

with the shape

    {"success_rate": 0.4, "eval_time": 25, "score": 52.0,
     "details": {"0": {"layout_id": 0, "success": true, "score": 100.0}, ...}}

`success_rate` is in [0, 1]; `score` is the mean partial-credit score in
[0, 100]. The reward is `success_rate` by default, or `score / 100` when
--metric score is given. Episodes that never ran count as failures.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys


def find_result(root: Path, task: str, policy: str, run_id: str) -> Path | None:
    base = root / "eval_result" / "RoboDojo" / task / policy
    if not base.is_dir():
        return None
    matches = [p for p in base.glob("*/*/*/_result.json") if p.parent.name == run_id]
    if not matches:
        return None
    return max(matches, key=lambda p: p.stat().st_mtime)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--policy", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--expected-episodes", default="native")
    parser.add_argument("--metric", choices=("success_rate", "score"), default="success_rate")
    parser.add_argument("--out-dir", type=Path, default=Path("/logs/verifier"))
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    reward_path = args.out_dir / "reward.txt"

    def finish(reward: float, message: str) -> int:
        reward = min(max(float(reward), 0.0), 1.0)
        reward_path.write_text(f"{reward:.6f}\n")
        print(f"[compute_reward] {message} -> reward={reward:.6f}")
        return 0

    result_path = find_result(args.root, args.task, args.policy, args.run_id)
    if result_path is None:
        return finish(0.0, f"no _result.json for run {args.run_id}")

    try:
        result = json.loads(result_path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        return finish(0.0, f"unreadable {result_path}: {exc}")
    shutil.copyfile(result_path, args.out_dir / "robodojo_result.json")

    eval_time = int(result.get("eval_time") or 0)
    if eval_time < 1:
        return finish(0.0, "eval_time < 1 (no episode completed)")

    success_rate = float(result.get("success_rate") or 0.0)
    score = float(result.get("score") or 0.0) / 100.0

    # If the run stopped early, the missing episodes count as failures.
    expected = eval_time
    if str(args.expected_episodes).lower() != "native":
        expected = max(eval_time, int(args.expected_episodes))
    scale = eval_time / expected
    success_rate *= scale
    score *= scale

    summary = {
        "task": args.task,
        "run_id": args.run_id,
        "episodes_completed": eval_time,
        "episodes_expected": expected,
        "success_rate": success_rate,
        "score": score,
        "metric": args.metric,
    }
    (args.out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    reward = success_rate if args.metric == "success_rate" else score
    return finish(reward, f"{eval_time}/{expected} episodes, success_rate={success_rate:.3f}, score={score:.3f}")


if __name__ == "__main__":
    sys.exit(main())
