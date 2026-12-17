#!/usr/bin/env bash
# Reference "solution" for a RoboDojo task.
#
# RoboDojo is an eval-only release: it ships no scripted expert, so there is no
# oracle that solves the task from scratch. This script therefore does one of
# two things:
#
#   * If ROBODOJO_ORACLE_POLICY_DIR points at a directory containing a working
#     model.py (plus any files it needs, e.g. a trained checkpoint loader), it
#     is installed as the agent policy. Use this to sanity-check the task with
#     a known-good policy.
#   * Otherwise the zero-action demo policy is installed. This exercises the
#     whole pipeline (policy server, Isaac Sim client, result file, reward) and
#     is expected to score 0.
set -euo pipefail

ROOT="${ROBODOJO_ROOT:-/workspace/RoboDojo}"
POLICY_DIR="${ROOT}/XPolicyLab/policy/agent_policy"

if [[ -n "${ROBODOJO_ORACLE_POLICY_DIR:-}" ]]; then
  if [[ ! -f "${ROBODOJO_ORACLE_POLICY_DIR}/model.py" ]]; then
    echo "[solve] ${ROBODOJO_ORACLE_POLICY_DIR}/model.py not found" >&2
    exit 1
  fi
  echo "[solve] installing oracle policy from ${ROBODOJO_ORACLE_POLICY_DIR}"
  cp -r "${ROBODOJO_ORACLE_POLICY_DIR}/." "${POLICY_DIR}/"
else
  echo "[solve] no oracle policy available; installing the zero-action demo policy (expected reward: 0)"
  cp "${ROOT}/XPolicyLab/policy/demo_policy/model.py" "${POLICY_DIR}/model.py"
fi
