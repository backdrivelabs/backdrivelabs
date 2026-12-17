#!/usr/bin/env bash
# Reference "solution" for a RoboLab task.
#
# RoboLab is an evaluation benchmark for policies trained on real-world data:
# it ships no scripted expert, so there is no oracle that solves the task from
# scratch. This script therefore does one of two things:
#
#   * If ROBOLAB_ORACLE_POLICY_DIR points at a directory containing a working
#     policy.py (plus any files it needs), it is installed as the agent policy.
#     Use this to sanity-check the task with a known-good policy, for example
#     a policy.py that forwards to a pi0.5 server.
#   * Otherwise the placeholder policy (hold still, gripper open) is left in
#     place. This exercises the whole pipeline (policy server, Isaac Sim,
#     results file, reward) and is expected to score 0.
set -euo pipefail

POLICY_DIR="${ROBOLAB_POLICY_DIR:-/workspace/agent_policy}"

if [[ -n "${ROBOLAB_ORACLE_POLICY_DIR:-}" ]]; then
  if [[ ! -f "${ROBOLAB_ORACLE_POLICY_DIR}/policy.py" ]]; then
    echo "[solve] ${ROBOLAB_ORACLE_POLICY_DIR}/policy.py not found" >&2
    exit 1
  fi
  echo "[solve] installing oracle policy from ${ROBOLAB_ORACLE_POLICY_DIR}"
  cp -r "${ROBOLAB_ORACLE_POLICY_DIR}/." "${POLICY_DIR}/"
else
  echo "[solve] no oracle policy available; keeping the placeholder policy (expected reward: 0)"
  [[ -f "${POLICY_DIR}/policy.py" ]] || { echo "[solve] ${POLICY_DIR}/policy.py is missing" >&2; exit 1; }
fi
