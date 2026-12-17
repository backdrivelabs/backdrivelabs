#!/usr/bin/env bash
# Build (and optionally push) the shared RoboLab base image used by every task.
#
#   bash robolab/base/build.sh            # build locally
#   PUSH=1 bash robolab/base/build.sh     # build and push
#
# Needs Docker with the NVIDIA Container Toolkit and access to
# nvcr.io/nvidia/isaac-lab. Allow roughly 40 GB of disk (Isaac Lab base image
# plus about 7 GB of RoboLab assets).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTEXT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"   # robolab/, so the harness can be copied in

# Keep in sync with generate.py (ROBOLAB_COMMIT) and base/Dockerfile.
ROBOLAB_COMMIT="${ROBOLAB_COMMIT:-364f1b8888b6e15f45a87bc918f815cc5ac845ab}"
ISAACLAB_TAG="${ISAACLAB_TAG:-2.2.0}"
BASE_IMAGE="${BASE_IMAGE:-ghcr.io/backdrivelabs/robolab-base:${ROBOLAB_COMMIT:0:7}}"

echo ">>> Building ${BASE_IMAGE}"
docker build \
  --build-arg ROBOLAB_COMMIT="${ROBOLAB_COMMIT}" \
  --build-arg ISAACLAB_TAG="${ISAACLAB_TAG}" \
  -t "${BASE_IMAGE}" \
  -f "${SCRIPT_DIR}/Dockerfile" "${CONTEXT_DIR}"

if [[ "${PUSH:-0}" == "1" ]]; then
  docker push "${BASE_IMAGE}"
fi

echo ">>> Done: ${BASE_IMAGE}"
