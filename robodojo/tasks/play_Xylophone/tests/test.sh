#!/usr/bin/env bash
# Harbor verifier for a RoboDojo task.
#
# Runs the official RoboDojo evaluation (policy server + Isaac Sim client on
# localhost) against the agent's policy in XPolicyLab/policy/agent_policy and
# writes the result to /logs/verifier/reward.txt.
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
TASK="${ROBODOJO_TASK:-${DEFAULT_ROBODOJO_TASK}}"
EVAL_NUM="${ROBODOJO_EVAL_NUM:-${DEFAULT_ROBODOJO_EVAL_NUM}}"
# RoboDojo never runs more episodes than the task's native count.
if [[ "${EVAL_NUM}" == "native" || "${EVAL_NUM}" -gt "${ROBODOJO_NATIVE_EVAL_NUM}" ]]; then
  EVAL_NUM="${ROBODOJO_NATIVE_EVAL_NUM}"
fi
SEED="${ROBODOJO_SEED:-0}"
ENV_CFG="${ROBODOJO_ENV_CFG:-arx_x5}"
ACTION_TYPE="${ROBODOJO_ACTION_TYPE:-ee}"
METRIC="${ROBODOJO_REWARD_METRIC:-success_rate}"
ROOT="${ROBODOJO_ROOT:-/workspace/RoboDojo}"
POLICY_NAME=agent_policy
POLICY_DIR="${ROOT}/XPolicyLab/policy/${POLICY_NAME}"

cd "${ROOT}" || fail "RoboDojo root not found: ${ROOT}"
[[ -f "${POLICY_DIR}/model.py" ]] || fail "missing ${POLICY_DIR}/model.py"

# ── 1. The simulator, task and reward code must be untouched ─────────────────
# The manifest ships with the tests, which Harbor uploads only at verification
# time, so the agent cannot rewrite it.
if ! sha256sum --quiet -c "${TESTS_DIR}/robodojo.sha256" > "${LOG_DIR}/integrity.log" 2>&1; then
  fail "RoboDojo source files were modified (see integrity.log); reward is 0"
fi

# ── 2. Restore the policy harness around the agent's model.py ────────────────
# deploy.py runs inside the simulator process with a handle on the environment,
# so it is replaced with a trusted copy. The launch scripts and deploy.yml are
# restored from the pinned demo_policy.
DEMO_DIR="${ROOT}/XPolicyLab/policy/demo_policy"
for f in __init__.py deploy.yml eval.sh setup_eval_policy_server.sh setup_eval_env_client.sh; do
  cp "${DEMO_DIR}/${f}" "${POLICY_DIR}/${f}" || fail "cannot restore ${f} from demo_policy"
done
sed -i "s/^policy_name:.*/policy_name: ${POLICY_NAME}/" "${POLICY_DIR}/deploy.yml"
cp "${TESTS_DIR}/harness/deploy.py" "${POLICY_DIR}/deploy.py"

# ── 3. Run the evaluation ────────────────────────────────────────────────────
# shellcheck disable=SC1091
source /root/miniconda3/etc/profile.d/conda.sh
conda activate RoboDojo

# A fresh, unguessable run id names the result directory, so results written
# before verification cannot be mistaken for this run.
export ROBODOJO_RUN_ID="harbor_$(date +%Y%m%d%H%M%S)_${RANDOM}${RANDOM}"
export ROBODOJO_SKIP_ASSET_CHECK=1

echo "[verifier] task=${TASK} eval_num=${EVAL_NUM} seed=${SEED} run_id=${ROBODOJO_RUN_ID}" \
  | tee -a "${LOG_DIR}/verifier.log"

bash scripts/robodojo.sh eval \
  --policy-dir "XPolicyLab/policy/${POLICY_NAME}" \
  --task "${TASK}" \
  --ckpt agent \
  --policy-env RoboDojo \
  --env-cfg "${ENV_CFG}" \
  --action-type "${ACTION_TYPE}" \
  --seed "${SEED}" \
  --eval-num "${EVAL_NUM}" \
  > "${LOG_DIR}/eval.log" 2>&1
eval_rc=$?
echo "[verifier] robodojo.sh eval exited with ${eval_rc}" | tee -a "${LOG_DIR}/verifier.log"

# ── 4. Turn _result.json into a reward ───────────────────────────────────────
# The exit code alone is not trusted: a valid _result.json with eval_time >= 1
# is required (same rule as upstream smoke acceptance).
python "${TESTS_DIR}/compute_reward.py" \
  --root "${ROOT}" \
  --task "${TASK}" \
  --policy "${POLICY_NAME}" \
  --run-id "${ROBODOJO_RUN_ID}" \
  --expected-episodes "${EVAL_NUM}" \
  --metric "${METRIC}" \
  --out-dir "${LOG_DIR}" 2>&1 | tee -a "${LOG_DIR}/verifier.log"

exit 0
