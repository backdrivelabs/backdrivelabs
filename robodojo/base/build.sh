#!/usr/bin/env bash
# Build (and optionally push) the shared RoboDojo base image used by every task.
#
#   bash robodojo/base/build.sh            # build locally
#   PUSH=1 bash robodojo/base/build.sh     # build and push
#
# Needs: Linux, NVIDIA driver >= 570, Docker + NVIDIA Container Toolkit, and
# roughly 300 GB of free disk. The upstream build alone takes about an hour.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Keep these in sync with generate.py (ROBODOJO_COMMIT) and the task Dockerfiles.
ROBODOJO_REPO="${ROBODOJO_REPO:-https://github.com/RoboDojo-Benchmark/RoboDojo.git}"
ROBODOJO_COMMIT="${ROBODOJO_COMMIT:-d419d611ff7c5541be986c43e63420fa70e792c8}"
ROBODOJO_ASSETS_REVISION="${ROBODOJO_ASSETS_REVISION:-main}"
UPSTREAM_IMAGE="${UPSTREAM_IMAGE:-robodojo:cuda12.8}"
BASE_IMAGE="${BASE_IMAGE:-ghcr.io/backdrivelabs/robodojo-base:${ROBODOJO_COMMIT:0:7}}"
WORK_DIR="${WORK_DIR:-${SCRIPT_DIR}/.build}"

mkdir -p "${WORK_DIR}"
SRC_DIR="${WORK_DIR}/RoboDojo"

if [[ ! -d "${SRC_DIR}/.git" ]]; then
  git clone "${ROBODOJO_REPO}" "${SRC_DIR}"
fi
git -C "${SRC_DIR}" fetch origin "${ROBODOJO_COMMIT}"
git -C "${SRC_DIR}" checkout --detach "${ROBODOJO_COMMIT}"
# IsaacLab, curobo and XPolicyLab are submodules pinned by the RoboDojo commit.
git -C "${SRC_DIR}" submodule update --init --recursive

echo ">>> Building upstream simulator image ${UPSTREAM_IMAGE}"
docker build -t "${UPSTREAM_IMAGE}" "${SRC_DIR}"

echo ">>> Building Harbor base image ${BASE_IMAGE}"
docker build \
  --build-arg ROBODOJO_UPSTREAM_IMAGE="${UPSTREAM_IMAGE}" \
  --build-arg ROBODOJO_ASSETS_REVISION="${ROBODOJO_ASSETS_REVISION}" \
  -t "${BASE_IMAGE}" \
  -f "${SCRIPT_DIR}/Dockerfile" "${SCRIPT_DIR}"

if [[ "${PUSH:-0}" == "1" ]]; then
  docker push "${BASE_IMAGE}"
fi

echo ">>> Done: ${BASE_IMAGE}"
