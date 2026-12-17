# syntax=docker/dockerfile:1
# Shared base image for every RoboTwin 2.0 Harbor task in this repo.
#
# RoboTwin ships no Dockerfile, so this follows its install guide
# (https://robotwin-platform.github.io/doc/usage/robotwin-install.html):
# CUDA + Vulkan, a Python 3.10 conda env named `RoboTwin`, scripts/_install.sh
# (SAPIEN, mplib, pytorch3d, CuRobo, XPolicyLab) and scripts/_download_assets.sh.
# On top of that it adds the `agent_policy` scaffold the agent edits.
#
# Build with base/build.sh.

ARG CUDA_IMAGE=nvidia/cuda:12.1.1-cudnn8-devel-ubuntu22.04
FROM ${CUDA_IMAGE}

SHELL ["/bin/bash", "-c"]

ENV DEBIAN_FRONTEND=noninteractive \
    NVIDIA_VISIBLE_DEVICES=all \
    NVIDIA_DRIVER_CAPABILITIES=all \
    CUDA_HOME=/usr/local/cuda \
    PATH=/root/miniconda3/bin:/usr/local/cuda/bin:${PATH} \
    FORCE_CUDA=1 \
    PIP_USER=0 \
    PYTHONNOUSERSITE=1

# ── System dependencies ──────────────────────────────────────────────────────
# Build tools for pytorch3d / CuRobo, ffmpeg for eval videos, and the headless
# GL / Vulkan runtime SAPIEN renders with.
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential cmake ninja-build pkg-config \
        git git-lfs wget curl ca-certificates unzip ffmpeg netcat-openbsd \
        libgl1 libglu1-mesa libglib2.0-0 libegl1 libvulkan1 vulkan-tools \
        libx11-6 libxext6 libxrender1 libsm6 libice6 libxrandr2 libxi6 \
    && git lfs install \
    && rm -rf /var/lib/apt/lists/*

# Point the GL / Vulkan loaders at the NVIDIA driver injected at run time.
RUN mkdir -p /usr/share/glvnd/egl_vendor.d /usr/share/vulkan/icd.d && \
    printf '%s\n' '{"file_format_version": "1.0.0", "ICD": {"library_path": "libEGL_nvidia.so.0"}}' \
        > /usr/share/glvnd/egl_vendor.d/10_nvidia.json && \
    printf '%s\n' '{"file_format_version": "1.0.0", "ICD": {"library_path": "libGLX_nvidia.so.0", "api_version": "1.3.242"}}' \
        > /usr/share/vulkan/icd.d/nvidia_icd.json

# ── Miniconda + RoboTwin env (Python 3.10) ───────────────────────────────────
RUN wget -q https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh -O /tmp/miniconda.sh && \
    bash /tmp/miniconda.sh -b -p /root/miniconda3 && rm -f /tmp/miniconda.sh && \
    conda config --set always_yes yes && \
    (conda tos accept --override-channels --channel https://repo.anaconda.com/pkgs/main || true) && \
    (conda tos accept --override-channels --channel https://repo.anaconda.com/pkgs/r || true) && \
    conda create -n RoboTwin python=3.10 -y && conda clean -afy

# ── RoboTwin source at the pinned commit (XPolicyLab is a submodule) ─────────
ARG ROBOTWIN_REPO=https://github.com/RoboTwin-Platform/RoboTwin.git
ARG ROBOTWIN_COMMIT=11702113eb0ef07d57222e2de88770d020b925c5
RUN git clone "${ROBOTWIN_REPO}" /workspace/RoboTwin && \
    cd /workspace/RoboTwin && \
    git checkout --detach "${ROBOTWIN_COMMIT}" && \
    git submodule update --init --recursive
WORKDIR /workspace/RoboTwin

# ── Python stack ─────────────────────────────────────────────────────────────
# scripts/_install.sh, minus the step that moves XPolicyLab to the tip of its
# main branch: the submodule stays at the commit RoboTwin pins. The edited copy
# lives next to the original so the tracked file stays byte-identical (the
# verifier checksums scripts/).
RUN source /root/miniconda3/etc/profile.d/conda.sh && conda activate RoboTwin && \
    sed '/update_xpolicylab\.sh/d' scripts/_install.sh > scripts/.harbor_install.sh && \
    bash scripts/.harbor_install.sh && \
    rm -f scripts/.harbor_install.sh && \
    python -m pip cache purge

# ── Assets (objects, embodiments, background textures) ───────────────────────
# From the Hugging Face dataset TianxingChen/RoboTwin2.0. The script also
# rewrites the embodiment config paths for this checkout location.
RUN source /root/miniconda3/etc/profile.d/conda.sh && conda activate RoboTwin && \
    bash scripts/_download_assets.sh

# ── Agent policy scaffold ────────────────────────────────────────────────────
# The agent implements XPolicyLab/policy/agent_policy/model.py. The rest of the
# directory is restored from demo_policy by the verifier.
RUN cp -r XPolicyLab/policy/demo_policy XPolicyLab/policy/agent_policy && \
    sed -i 's/^policy_name:.*/policy_name: agent_policy/' XPolicyLab/policy/agent_policy/deploy.yml

RUN echo 'source /root/miniconda3/etc/profile.d/conda.sh && conda activate RoboTwin' >> /root/.bashrc && \
    mkdir -p /logs/agent /logs/verifier /workspace/RoboTwin/eval_result

ENV ROBOTWIN_ROOT=/workspace/RoboTwin \
    PYTHONPATH=/workspace/RoboTwin

CMD ["sleep", "infinity"]
