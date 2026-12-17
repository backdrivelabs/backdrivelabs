#!/usr/bin/env bash
# Harbor verifier for a RoboLab task.
#
# Starts the agent's policy in its own process (serve_policy.py), runs
# RoboLab's evaluation loop against it in Isaac Sim (run_eval.py), and writes
# the success rate to /logs/verifier/reward.txt.
set -uo pipefail

TESTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HARNESS="${TESTS_DIR}/harness"   # trusted copies; /workspace/harness is ignored
LOG_DIR=/logs/verifier
mkdir -p "${LOG_DIR}"

SERVER_PID=""
cleanup() {
  [[ -n "${SERVER_PID}" ]] && kill "${SERVER_PID}" 2>/dev/null
  # Whatever happened, Harbor must find a reward.
  [[ -s "${LOG_DIR}/reward.txt" ]] || echo 0 > "${LOG_DIR}/reward.txt"
}
trap cleanup EXIT

fail() {
  echo "[verifier] $*" | tee -a "${LOG_DIR}/verifier.log" >&2
  echo 0 > "${LOG_DIR}/reward.txt"
  exit 0
}

# Per-task defaults; [verifier.env] in task.toml can override any of them.
# shellcheck disable=SC1091
source "${TESTS_DIR}/task.env"
TASK="${ROBOLAB_TASK:-${DEFAULT_ROBOLAB_TASK}}"
NUM_ENVS="${ROBOLAB_NUM_ENVS:-${DEFAULT_ROBOLAB_NUM_ENVS}}"
NUM_RUNS="${ROBOLAB_NUM_RUNS:-${DEFAULT_ROBOLAB_NUM_RUNS}}"
SEED="${ROBOLAB_SEED:-0}"
VIDEO_MODE="${ROBOLAB_VIDEO_MODE:-none}"
INIT_POSE_NOISE="${ROBOLAB_INIT_POSE_NOISE:-}"
PORT="${ROBOLAB_POLICY_PORT:-8765}"
ROOT="${ROBOLAB_ROOT:-/workspace/robolab}"
POLICY_DIR="${ROBOLAB_POLICY_DIR:-/workspace/agent_policy}"
PY="${ISAAC_PYTHON:-/workspace/isaaclab/_isaac_sim/python.sh}"

cd "${ROOT}" || fail "RoboLab root not found: ${ROOT}"
[[ -f "${POLICY_DIR}/policy.py" ]] || fail "missing ${POLICY_DIR}/policy.py"

# ── 1. The RoboLab package (tasks, success checks, eval loop) must be untouched
# The manifest ships with the tests, which Harbor uploads only at verification
# time, so the agent cannot rewrite it.
if ! sha256sum --quiet -c "${TESTS_DIR}/robolab.sha256" > "${LOG_DIR}/integrity.log" 2>&1; then
  fail "RoboLab source files were modified (see integrity.log); reward is 0"
fi

# ── 2. Start the agent's policy server ───────────────────────────────────────
"${PY}" "${HARNESS}/serve_policy.py" --policy-dir "${POLICY_DIR}" --host 127.0.0.1 --port "${PORT}" \
  > "${LOG_DIR}/policy_server.log" 2>&1 &
SERVER_PID=$!

# The port opens only after the policy has loaded, which may take a while.
ready=0
for _ in $(seq 1 "${ROBOLAB_SERVER_WAIT_SEC:-900}"); do
  if ! kill -0 "${SERVER_PID}" 2>/dev/null; then
    fail "policy server exited during start-up (see policy_server.log)"
  fi
  if (exec 3<>"/dev/tcp/127.0.0.1/${PORT}") 2>/dev/null; then
    ready=1
    break
  fi
  sleep 1
done
[[ "${ready}" == "1" ]] || fail "policy server did not open port ${PORT} in time"

# ── 3. Run the evaluation ────────────────────────────────────────────────────
# A fresh, unguessable output folder, so results written before verification
# cannot be mistaken for this run.
RUN_NAME="harbor_$(date +%Y%m%d%H%M%S)_${RANDOM}${RANDOM}"
EXTRA_ARGS=()
if [[ -n "${INIT_POSE_NOISE}" ]]; then
  # shellcheck disable=SC2206
  EXTRA_ARGS+=(--init-pose-noise ${INIT_POSE_NOISE})
fi

echo "[verifier] task=${TASK} num_envs=${NUM_ENVS} num_runs=${NUM_RUNS} seed=${SEED} run=${RUN_NAME}" \
  | tee -a "${LOG_DIR}/verifier.log"

"${PY}" "${HARNESS}/run_eval.py" \
  --headless \
  --task "${TASK}" \
  --num-envs "${NUM_ENVS}" \
  --num-runs "${NUM_RUNS}" \
  --seed "${SEED}" \
  --instruction-type default \
  --video-mode "${VIDEO_MODE}" \
  --output-folder-name "${RUN_NAME}" \
  --policy-uri "ws://127.0.0.1:${PORT}" \
  "${EXTRA_ARGS[@]}" \
  > "${LOG_DIR}/eval.log" 2>&1
eval_rc=$?
echo "[verifier] run_eval.py exited with ${eval_rc}" | tee -a "${LOG_DIR}/verifier.log"

# ── 4. Turn episode_results.jsonl into a reward ──────────────────────────────
"${PY}" "${TESTS_DIR}/compute_reward.py" \
  --results "${ROOT}/output/${RUN_NAME}/episode_results.jsonl" \
  --task "${TASK}" \
  --expected-episodes "$(( NUM_ENVS * NUM_RUNS ))" \
  --out-dir "${LOG_DIR}" 2>&1 | tee -a "${LOG_DIR}/verifier.log"

exit 0
