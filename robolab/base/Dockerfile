# syntax=docker/dockerfile:1
# Shared base image for every RoboLab Harbor task in this repo.
#
# Mirrors RoboLab's own docker/Dockerfile (Isaac Lab base image, assets and
# code under /workspace/robolab, `pip install -e .` with Isaac's Python), but
# clones the pinned commit instead of copying a local checkout, and adds the
# agent's policy scaffold and the evaluation harness.
#
# Build with base/build.sh: the build context must be the robolab/ directory
# of this repo, because the harness is copied from template/tests/harness.
#
# The Isaac Lab / Isaac Sim stack is selected by the base image tag:
#   2.2.0 -> Isaac Lab 2.2.0 / Isaac Sim 5.0 (RoboLab's default)
ARG ISAACLAB_TAG=2.2.0
FROM nvcr.io/nvidia/isaac-lab:${ISAACLAB_TAG}

USER 0:0
SHELL ["/bin/bash", "-c"]

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential git git-lfs ffmpeg netcat-openbsd \
    && git lfs install \
    && rm -rf /var/lib/apt/lists/*

ENV OMNI_KIT_ACCEPT_EULA=YES \
    ACCEPT_EULA=Y \
    ROBOLAB_ROOT=/workspace/robolab \
    ISAAC_PYTHON=/workspace/isaaclab/_isaac_sim/python.sh

# ── RoboLab source and assets at the pinned commit ───────────────────────────
# Assets (about 7 GB of USD scenes, objects and textures) are stored in Git LFS.
ARG ROBOLAB_REPO=https://github.com/NVlabs/RoboLab.git
ARG ROBOLAB_COMMIT=364f1b8888b6e15f45a87bc918f815cc5ac845ab
RUN git clone "${ROBOLAB_REPO}" /workspace/robolab && \
    cd /workspace/robolab && \
    git checkout --detach "${ROBOLAB_COMMIT}" && \
    git lfs pull && \
    rm -rf .git/lfs/objects
WORKDIR /workspace/robolab

# The base image already provides the matching Isaac Lab / Isaac Sim, so this
# only pulls RoboLab's non-Isaac dependencies (same as upstream).
RUN GIT_LFS_SKIP_SMUDGE=1 ${ISAAC_PYTHON} -m pip install --no-cache-dir -e .

# ── Agent policy scaffold and evaluation harness ─────────────────────────────
# /workspace/agent_policy/policy.py is what the agent edits. /workspace/harness
# holds the same server, client and runner the verifier uses, so the agent can
# run the exact evaluation locally. The verifier uses its own copies.
COPY base/agent_policy/ /workspace/agent_policy/
COPY template/tests/harness/ /workspace/harness/

RUN ln -sf "${ISAAC_PYTHON}" /usr/local/bin/isaac-python && \
    mkdir -p /logs/agent /logs/verifier /workspace/robolab/output

CMD ["sleep", "infinity"]
