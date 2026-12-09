# The Showcase Studio app itself (the `showcase` command).
# Untrusted projects never run in this image: they run in sandbox/Dockerfile.
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 studio

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SHOWCASE_JOBS_DIR=/data/jobs \
    SHOWCASE_VOICE_DIR=/data/voice-samples

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install ".[fast]"

USER studio
WORKDIR /data
ENTRYPOINT ["showcase"]
CMD ["--help"]
