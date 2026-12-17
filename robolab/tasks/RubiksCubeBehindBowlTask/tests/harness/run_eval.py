"""Evaluate the agent's policy server on RoboLab tasks.

Modeled on RoboLab's policies/pi0_family/run.py: launch Isaac Sim, register
the default DROID joint-position environments, and hand RoboLab's shared
evaluation loop a client that talks to `serve_policy.py`.

Run from the RoboLab repo root with Isaac's Python, with the policy server
already listening:

    /workspace/isaaclab/_isaac_sim/python.sh run_eval.py \
        --task BananaInBowlTask --num-envs 10 --headless \
        --policy-uri ws://127.0.0.1:8765

Results go to <robolab>/output/<output-folder-name>/episode_results.jsonl.
"""

import argparse
from pathlib import Path
import sys
import traceback

import cv2  # noqa: F401 -- must be imported before isaaclab (same as upstream runners)
from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser(description="Evaluate the agent's policy server on RoboLab tasks.")
parser.add_argument("--policy-uri", "--policy_uri", type=str, default="ws://127.0.0.1:8765",
                    help="WebSocket URI of serve_policy.py (default: ws://127.0.0.1:8765).")
parser.add_argument("--policy-label", "--policy_label", type=str, default="agent_policy",
                    help="Label stamped into the output folder and results (default: agent_policy).")

from robolab.eval.runner import add_common_eval_args, run_evaluation  # noqa: E402

add_common_eval_args(parser)
AppLauncher.add_app_launcher_args(parser)

args_cli, _ = parser.parse_known_args()
args_cli.enable_cameras = True

app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

import robolab.constants  # noqa: E402
from robolab.registrations.droid.auto_env_registrations_jointpos import auto_register_droid_envs  # noqa: E402

# The client sits next to this script.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_client import AgentPolicyClient  # noqa: E402

robolab.constants.ENABLE_SUBTASK_PROGRESS_CHECKING = args_cli.enable_subtask

auto_register_droid_envs(task_dirs=args_cli.task_dirs, task=args_cli.task)


def make_client(args: argparse.Namespace) -> AgentPolicyClient:
    return AgentPolicyClient(uri=args.policy_uri)


def main() -> None:
    run_evaluation(args_cli, policy=args_cli.policy_label, client_factory=make_client)
    simulation_app.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001 - mirror upstream runners: report, close the app, exit non-zero
        print(f"[RoboLab] Terminated with error: {e}")
        traceback.print_exc()
        simulation_app.close()
        sys.exit(1)
