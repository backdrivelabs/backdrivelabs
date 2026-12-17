# syntax=docker/dockerfile:1
# Shared base image for every RoboDojo Harbor task in this repo.
#
# It layers three things on top of the upstream RoboDojo simulator image
# (built from the RoboDojo repo's own Dockerfile, see build.sh):
#   1. the simulation Assets, baked in (upstream mounts them at run time, which
#      a Harbor task cannot rely on);
#   2. an `agent_policy` scaffold under XPolicyLab/policy/, copied from the
#      pinned XPolicyLab `demo_policy`, which is what the agent edits;
#   3. shell setup so `docker exec` sessions land in the RoboDojo conda env.
#
# Build with base/build.sh; do not `docker build` this file directly unless the
# upstream image already exists locally.

ARG ROBODOJO_UPSTREAM_IMAGE=robodojo:cuda12.8
FROM ${ROBODOJO_UPSTREAM_IMAGE}

SHELL ["/bin/bash", "-c"]
WORKDIR /workspace/RoboDojo

# ── Assets (robots, objects, materials, eval layouts) ────────────────────────
# Pulled from the Hugging Face dataset RoboDojo-Benchmark/RoboDojo. Baking them
# at /workspace/RoboDojo/Assets also keeps the absolute paths that the curobo
# robot configs record valid at run time.
ARG ROBODOJO_ASSETS_REVISION=main
RUN source /root/miniconda3/etc/profile.d/conda.sh && conda activate RoboDojo && \
    HF_REVISION="${ROBODOJO_ASSETS_REVISION}" bash scripts/init_assets.sh && \
    rm -rf .cache/robodojo_assets_repo/.git/lfs/tmp

# ── Agent policy scaffold ────────────────────────────────────────────────────
# The agent implements XPolicyLab/policy/agent_policy/model.py. Everything else
# in that directory is restored from demo_policy by the verifier.
RUN cp -r XPolicyLab/policy/demo_policy XPolicyLab/policy/agent_policy && \
    sed -i 's/^policy_name:.*/policy_name: agent_policy/' XPolicyLab/policy/agent_policy/deploy.yml && \
    source /root/miniconda3/etc/profile.d/conda.sh && conda activate RoboDojo && \
    python -m pip install -e XPolicyLab

# ── Interactive / exec shells use the simulator env ──────────────────────────
RUN echo 'source /root/miniconda3/etc/profile.d/conda.sh && conda activate RoboDojo' >> /root/.bashrc && \
    mkdir -p /logs/agent /logs/verifier /workspace/RoboDojo/eval_result

ENV ROBODOJO_ROOT=/workspace/RoboDojo \
    ROBODOJO_SKIP_ASSET_CHECK=1

# Harbor keeps the container alive itself and execs into it, so the upstream
# entrypoint (which only activates conda) is not needed.
ENTRYPOINT []
CMD ["sleep", "infinity"]
