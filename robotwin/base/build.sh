#!/usr/bin/env bash
# Build (and optionally push) the shared RoboTwin base image used by every task.
#
#   bash robotwin/base/build.sh            # build locally
#   PUSH=1 bash robotwin/base/build.sh     # build and push
#
# Needs Docker with the NVIDIA Container Toolkit. The image downloads the
# RoboTwin assets, so allow tens of GB of disk.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Keep in sync with generate.py (ROBOTWIN_COMMIT) and the task Dockerfiles.
ROBOTWIN_COMMIT="${ROBOTWIN_COMMIT:-11702113eb0ef07d57222e2de88770d020b925c5}"
BASE_IMAGE="${BASE_IMAGE:-ghcr.io/backdrivelabs/robotwin-base:${ROBOTWIN_COMMIT:0:7}}"

echo ">>> Building ${BASE_IMAGE}"
docker build \
  --build-arg ROBOTWIN_COMMIT="${ROBOTWIN_COMMIT}" \
  -t "${BASE_IMAGE}" \
  -f "${SCRIPT_DIR}/Dockerfile" "${SCRIPT_DIR}"

if [[ "${PUSH:-0}" == "1" ]]; then
  docker push "${BASE_IMAGE}"
fi

echo ">>> Done: ${BASE_IMAGE}"
