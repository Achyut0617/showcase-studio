"""Render offline English speech. Only the explicit XTTS mode reads a recording."""

import os
import shutil
import subprocess
import wave
from pathlib import Path


def validate_voice(voice: str) -> None:
    """Check the selected tools without loading a model or rendering audio."""
    if voice == "silent":
        return
    if voice == "espeak-ng":
        if not shutil.which("espeak-ng"):
            raise ValueError("Missing export tool: espeak-ng")
    elif voice == "xtts":
        from showcase.agents.personal_voice import verified_inputs

        verified_inputs()
    else:
        raise ValueError(f"Unknown narration voice: {voice}")


def synthesize(rows: list[dict], folder: Path, voice: str) -> None:
    """Write one numbered WAV per shot into a fresh working directory."""
    if voice == "xtts":
        from showcase.agents.personal_voice import render_personal

        render_personal(rows, folder)
        return
    validate_voice(voice)
    if voice == "espeak-ng":
        for index, row in enumerate(rows, 1):
            speak(row["text"], folder / f"{index}.wav")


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
