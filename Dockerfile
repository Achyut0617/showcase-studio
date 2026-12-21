# The Showcase Studio app itself (the `showcase` command).
# Untrusted projects never run in this image: they run in sandbox/Dockerfile.
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
       ffmpeg espeak-ng fonts-dejavu-core \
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
RUN python - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from showcase.agents.encode import encode
from showcase.agents.media_check import inspect_video

with TemporaryDirectory() as directory:
    root = Path(directory)
    rows = [dict(kind="title", chapter="Demo", text="Hello world", seconds=2,
                 simulated=False, missing=False, file=None)]
    encode(root, root, rows, silent=False)
    inspect_video(root / "showcase.mp4", rows[0]["seconds"])
PY
WORKDIR /data
ENTRYPOINT ["showcase"]
CMD ["--help"]
