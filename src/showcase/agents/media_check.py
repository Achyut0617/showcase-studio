"""Reject missing streams or a truncated export before making the preview visible."""

import json
import math
import subprocess
from pathlib import Path


def inspect_video(path: Path, expected: float) -> dict:
    if not math.isfinite(expected) or expected <= 0:
        raise ValueError("Invalid planned duration")
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-of", "json", "-show_entries",
         "stream=codec_type,codec_name,width,height,duration", str(path.resolve())],
        timeout=30, check=True, capture_output=True,
    )
    try:
        raw = json.loads(result.stdout)["streams"]
        streams = {}
        if not isinstance(raw, list):
            raise TypeError("expected a stream list")
        for stream in raw:
            kind = stream["codec_type"]
            if kind not in ("audio", "video") or kind in streams:
                raise ValueError(f"Unexpected or duplicate {kind} stream")
            streams[kind] = stream
    except (KeyError, TypeError) as exc:
        raise ValueError("Invalid FFprobe stream metadata") from exc
    for kind, codec in (("video", "h264"), ("audio", "aac")):
        stream = streams.get(kind, {})
        if stream.get("codec_name") != codec:
            raise ValueError(f"Expected a {codec} {kind} stream")
        try:
            duration = float(stream["duration"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Missing or invalid {kind} stream duration") from exc
        if not math.isfinite(duration) or abs(duration - expected) > 0.25:
            raise ValueError(f"Unexpected {kind} duration {duration}, planned {expected}")
    video = streams["video"]
    if (video.get("width"), video.get("height")) != (1280, 720):
        width, height = video.get("width"), video.get("height")
        raise ValueError(f"Expected 1280x720 video, got {width}x{height}")
    return streams
