"""Standard offline English narration. No speaker recordings are read."""

import os
import shutil
import subprocess
import wave
from pathlib import Path


def speak(text: str, path: Path) -> float:
    executable = shutil.which("espeak-ng")
    if not executable:
        raise ValueError("Missing export tool: espeak-ng")
    # Portable Windows builds may crash if they cannot find their data directory.
    env = os.environ.copy()
    parent = Path(executable).resolve().parent
    if (parent / "espeak-ng-data").is_dir():
        env.setdefault("ESPEAK_DATA_PATH", str(parent))
    # Use a short filename because some eSpeak builds truncate long -w paths.
    subprocess.run(
        [str(Path(executable).absolute()), "-v", "en", "-s", "155", "-w", path.name, "--stdin"],
        cwd=path.parent,
        input=text.encode("utf-8"), env=env, check=True, timeout=60, capture_output=True,
    )
    with wave.open(str(path), "rb") as audio:
        duration = audio.getnframes() / audio.getframerate()
    if duration <= 0:
        raise ValueError("Empty narration audio")
    return duration
