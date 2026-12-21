"""Standard offline English narration. No speaker recordings are read."""

import subprocess
import wave
from pathlib import Path


def speak(text: str, path: Path) -> float:
    subprocess.run(
        ["espeak-ng", "-v", "en", "-s", "155", "-w", str(path), "--stdin"],
        input=text.encode("utf-8"), check=True, timeout=60, capture_output=True,
    )
    with wave.open(str(path), "rb") as audio:
        duration = audio.getnframes() / audio.getframerate()
    if duration <= 0:
        raise ValueError("Empty narration audio")
    return duration
