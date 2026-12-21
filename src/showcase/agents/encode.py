"""Encode segments on a shared 25 fps clock and join without re-encoding."""

import math
import subprocess
from pathlib import Path

from showcase.agents.cards import card
from showcase.agents.snapshots import snapshot
from showcase.agents.speech import speak


def _ffmpeg(folder: Path, args: list[str]) -> None:
    subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *args],
        cwd=folder, timeout=600, check=True, capture_output=True,
    )


def encode(root: Path, folder: Path, rows: list[dict], silent: bool) -> None:
    parts = []
    for i, row in enumerate(rows, 1):
        audio = ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono"]
        length = row["seconds"]
        if not silent:
            length = max(length, speak(row["text"], folder / "voice.wav") + 0.35)
            audio = ["-i", "voice.wav"]
        row["seconds"] = math.ceil(length * 25) / 25
        filters = card(folder, row, snapshot(root, row), i, len(rows))
        filename = f"part{i}.mkv"
        _ffmpeg(folder, [
            "-f", "lavfi", "-i", "color=c=0x091421:s=1280x720:r=25", *audio,
            "-vf", filters, "-af", "apad", "-t", str(row["seconds"]),
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "1", filename,
        ])
        parts.append(f"file '{filename}'")
    (folder / "parts.txt").write_text("\n".join(parts) + "\n", encoding="ascii")
    _ffmpeg(folder, [
        "-f", "concat", "-safe", "1", "-i", "parts.txt", "-c:v", "copy",
        "-c:a", "aac", "-movflags", "+faststart", "showcase.mp4",
    ])
