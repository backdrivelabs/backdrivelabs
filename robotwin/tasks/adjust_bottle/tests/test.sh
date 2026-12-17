#!/usr/bin/env bash
# Harbor verifier for a RoboTwin 2.0 task.
#
# Runs the RoboTwin evaluation (XPolicyLab policy server + SAPIEN simulator on
# localhost) against the agent's policy in XPolicyLab/policy/agent_policy and
# writes the success rate to /logs/verifier/reward.txt.
set -uo pipefail

TESTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR=/logs/verifier
mkdir -p "${LOG_DIR}"

# Whatever happens below, Harbor must find a reward.
write_zero() { [[ -s "${LOG_DIR}/reward.txt" ]] || echo 0 > "${LOG_DIR}/reward.txt"; }
trap write_zero EXIT

fail() {
  echo "[verifier] $*" | tee -a "${LOG_DIR}/verifier.log" >&2
  echo 0 > "${LOG_DIR}/reward.txt"
  exit 0
}

# Per-task defaults; [verifier.env] in task.toml can override any of them.
# shellcheck disable=SC1091
source "${TESTS_DIR}/task.env"
TASK="${ROBOTWIN_TASK:-${DEFAULT_ROBOTWIN_TASK}}"
TASK_CONFIG="${ROBOTWIN_TASK_CONFIG:-${DEFAULT_ROBOTWIN_TASK_CONFIG}}"
TEST_NUM="${ROBOTWIN_TEST_NUM:-${DEFAULT_ROBOTWIN_TEST_NUM}}"
SEED="${ROBOTWIN_SEED:-0}"
ENV_CFG_TYPE="${ROBOTWIN_ENV_CFG_TYPE:-arx_x5}"
ACTION_TYPE="${ROBOTWIN_ACTION_TYPE:-joint}"
ROOT="${ROBOTWIN_ROOT:-/workspace/RoboTwin}"
POLICY_NAME=agent_policy
POLICY_DIR="${ROOT}/XPolicyLab/policy/${POLICY_NAME}"
CKPT=agent

cd "${ROOT}" || fail "RoboTwin root not found: ${ROOT}"
[[ -f "${POLICY_DIR}/model.py" ]] || fail "missing ${POLICY_DIR}/model.py"

# ── 1. The simulator, task and success-check code must be untouched ──────────
# The manifest ships with the tests, which Harbor uploads only at verification
# time, so the agent cannot rewrite it.
if ! sha256sum --quiet -c "${TESTS_DIR}/robotwin.sha256" > "${LOG_DIR}/integrity.log" 2>&1; then
  fail "RoboTwin source files were modified (see integrity.log); reward is 0"
fi

# ── 2. Restore the policy harness around the agent's model.py ────────────────
DEMO_DIR="${ROOT}/XPolicyLab/policy/demo_policy"
for f in __init__.py deploy.py deploy.yml eval.sh setup_eval_policy_server.sh setup_eval_env_client.sh; do
  cp "${DEMO_DIR}/${f}" "${POLICY_DIR}/${f}" || fail "cannot restore ${f} from demo_policy"
done
sed -i "s/^policy_name:.*/policy_name: ${POLICY_NAME}/" "${POLICY_DIR}/deploy.yml"

# ── 3. Run the evaluation ────────────────────────────────────────────────────
# shellcheck disable=SC1091
source /root/miniconda3/etc/profile.d/conda.sh
conda activate RoboTwin

# Results from the agent's own trial runs are moved out of the way, so the
# only result directory left afterwards belongs to this run.
RESULT_PARENT="${ROOT}/eval_result/${TASK}/${POLICY_NAME}"
if [[ -e "${RESULT_PARENT}" ]]; then
  mv "${RESULT_PARENT}" "${RESULT_PARENT}.pre_verifier.$(date +%s)"
fi

# Extra flags for scripts/eval_policy_xpolicylab.py, one token per line. This
# is the same mechanism RoboTwin's own multi-task scheduler uses.
ARGS_FILE="$(mktemp /tmp/robotwin_eval_args.XXXXXX)"
printf '%s\n' --task_config "${TASK_CONFIG}" --test_num "${TEST_NUM}" > "${ARGS_FILE}"
export ROBOTWIN_EVAL_ARGS_FILE="${ARGS_FILE}"

echo "[verifier] task=${TASK} task_config=${TASK_CONFIG} test_num=${TEST_NUM} seed=${SEED} action_type=${ACTION_TYPE}" \
  | tee -a "${LOG_DIR}/verifier.log"

# eval.sh <bench> <task> <ckpt> <env_cfg_type> <action_type> <seed>
#         <policy_gpu> <env_gpu> <policy_conda_env> <eval_conda_env>
# Policy scripts expect to run from the policy directory.
(
  cd "${POLICY_DIR}" && \
  bash eval.sh RoboTwin "${TASK}" "${CKPT}" "${ENV_CFG_TYPE}" "${ACTION_TYPE}" "${SEED}" 0 0 RoboTwin RoboTwin
) > "${LOG_DIR}/eval.log" 2>&1
eval_rc=$?
echo "[verifier] eval.sh exited with ${eval_rc}" | tee -a "${LOG_DIR}/verifier.log"
rm -f "${ARGS_FILE}"

# ── 4. Turn _result.txt into a reward ────────────────────────────────────────
python "${TESTS_DIR}/compute_reward.py" \
  --root "${ROOT}" \
  --task "${TASK}" \
  --policy "${POLICY_NAME}" \
  --task-config "${TASK_CONFIG}" \
  --out-dir "${LOG_DIR}" 2>&1 | tee -a "${LOG_DIR}/verifier.log"

exit 0
