"""Encode segments on a shared 25 fps clock and join without re-encoding."""

import math
import subprocess
import wave
from pathlib import Path

from showcase.agents.cards import card, diagram
from showcase.agents.snapshots import FPS, playback
from showcase.agents.speech import speak


def _ffmpeg(folder: Path, args: list[str]) -> None:
    subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *args],
        cwd=folder, timeout=600, check=True, capture_output=True,
    )


def _prepared_audio(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as audio:
            if not audio.getnframes():
                raise ValueError(f"Empty narration audio: {path.name}")
            return audio.getnframes() / audio.getframerate()
    except (EOFError, wave.Error) as exc:
        raise ValueError(f"Invalid narration audio: {path.name}") from exc


def encode(root: Path, folder: Path, rows: list[dict], silent: bool, *,
           audio_dir: Path | None = None) -> None:
    for i, row in enumerate(rows, 1):
        audio = ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono"]
        length = row["seconds"]
        if not silent:
            if audio_dir is None:
                path = folder / "voice.wav"
                seconds = speak(row["text"], path)
            else:
                path = audio_dir / f"{i}.wav"
                seconds = _prepared_audio(path)
            length = max(length, seconds + 0.35)
            audio = ["-i", str(path.resolve())]
        frame = None
        if row["file"]:
            row["seconds"] = playback(root, folder, row, length)
        else:
            row["seconds"] = math.ceil(length * FPS) / FPS
            frame = diagram(root) if row["kind"] == "diagram" else ""
        filters = card(folder, row, frame, i, len(rows))
        _ffmpeg(folder, [
            "-f", "lavfi", "-i", f"color=c=0x091421:s=1280x720:r={FPS}", *audio,
            "-vf", filters, "-af", "apad", "-t", str(row["seconds"]),
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "1", f"part{i}.mkv",
        ])
    join_parts(folder, list(range(1, len(rows) + 1)), "showcase.mp4")


def join_parts(folder: Path, indices: list[int], filename: str) -> None:
    """Join ordered, 1-based shot numbers while preserving the original parts."""
    parts = [f"file 'part{i}.mkv'" for i in indices]
    (folder / "parts.txt").write_text("\n".join(parts) + "\n", encoding="ascii")
    _ffmpeg(folder, [
        "-f", "concat", "-safe", "1", "-i", "parts.txt", "-c:v", "copy",
        "-c:a", "aac", "-movflags", "+faststart", filename,
    ])
