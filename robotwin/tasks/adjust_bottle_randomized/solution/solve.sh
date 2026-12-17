#!/usr/bin/env bash
# Reference "solution" for a RoboTwin task.
#
# RoboTwin's scripted experts (`play_once` in envs/<task>.py) plan with
# privileged simulator state, which a policy served through XPolicyLab never
# sees, so they cannot be used as an oracle here. This script therefore does
# one of two things:
#
#   * If ROBOTWIN_ORACLE_POLICY_DIR points at a directory containing a working
#     model.py (plus any files it needs, e.g. a trained checkpoint loader), it
#     is installed as the agent policy. Use this to sanity-check the task with
#     a known-good policy.
#   * Otherwise the zero-action demo policy is installed. This exercises the
#     whole pipeline (policy server, simulator, result file, reward) and is
#     expected to score 0.
set -euo pipefail

ROOT="${ROBOTWIN_ROOT:-/workspace/RoboTwin}"
POLICY_DIR="${ROOT}/XPolicyLab/policy/agent_policy"

if [[ -n "${ROBOTWIN_ORACLE_POLICY_DIR:-}" ]]; then
  if [[ ! -f "${ROBOTWIN_ORACLE_POLICY_DIR}/model.py" ]]; then
    echo "[solve] ${ROBOTWIN_ORACLE_POLICY_DIR}/model.py not found" >&2
    exit 1
  fi
  echo "[solve] installing oracle policy from ${ROBOTWIN_ORACLE_POLICY_DIR}"
  cp -r "${ROBOTWIN_ORACLE_POLICY_DIR}/." "${POLICY_DIR}/"
else
  echo "[solve] no oracle policy available; installing the zero-action demo policy (expected reward: 0)"
  cp "${ROOT}/XPolicyLab/policy/demo_policy/model.py" "${POLICY_DIR}/model.py"
fi
