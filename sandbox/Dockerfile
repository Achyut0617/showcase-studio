# Base sandbox image: untrusted projects are built and run only inside this.
# Run it through showcase.agents.runner.sandbox.docker_run_args, which adds network, CPU,
# memory and privilege limits.
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git nodejs npm ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && npm install -g --no-fund --no-audit pnpm yarn \
    && npm cache clean --force \
    && pip install --no-cache-dir uv poetry \
    && useradd --create-home --uid 1000 runner

# The root filesystem is read-only at run time and only /tmp is writable, so
# point every tool cache there instead of the runner's home folder.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    XDG_CACHE_HOME=/tmp/.cache \
    npm_config_cache=/tmp/.npm \
    npm_config_update_notifier=false \
    npm_config_store_dir=/tmp/.pnpm-store \
    YARN_CACHE_FOLDER=/tmp/.yarn \
    UV_CACHE_DIR=/tmp/.uv-cache \
    UV_LINK_MODE=copy \
    POETRY_CACHE_DIR=/tmp/.poetry \
    POETRY_VIRTUALENVS_IN_PROJECT=true \
    POETRY_NO_INTERACTION=1

WORKDIR /work
USER runner
CMD ["bash"]
