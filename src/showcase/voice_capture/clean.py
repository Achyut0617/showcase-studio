"""Remove steady background noise (fans, traffic, hum) from a take with DeepFilterNet.

DeepFilterNet is an open-source speech-enhancement model that runs in real time on an
ordinary CPU. It is an optional extra (it pulls in PyTorch, about 1 GB), so this module
only calls its ``deepFilter`` command when it is installed and explains how to get it
otherwise. Cleaning cannot fix everything: other people talking, strong echo or clipped
audio stay bad, which is why every cleaned file is checked again.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

INSTALL_HINT = (
    "noise cleaning needs DeepFilterNet, which is not installed. Install it with\n"
    "    pip install -e .[voice-clean]\n"
    "(about 1 GB, it includes PyTorch), then run this command again."
)


class CleanError(Exception):
    pass


def find_deepfilter() -> str | None:
    return shutil.which("deepFilter")


def clean_file(source: Path, out_dir: Path, runner=subprocess.run) -> Path:
    """Write a cleaned copy of ``source`` into ``out_dir`` and return its path."""
    source = Path(source)
    if not source.is_file():
        raise CleanError(f"{source}: no such recording")
    if source.suffix.lower() != ".wav":
        raise CleanError(f"{source.name}: DeepFilterNet reads WAV only; convert it first "
                         f"(ffmpeg -i {source.name} {source.stem}.wav)")
    exe = find_deepfilter()
    if exe is None:
        raise CleanError(INSTALL_HINT)
    out_dir.mkdir(parents=True, exist_ok=True)
    before = set(out_dir.glob("*.wav"))
    result = runner([exe, str(source), "--output-dir", str(out_dir)],
                    capture_output=True, text=True)
    if result.returncode != 0:
        raise CleanError(f"DeepFilterNet failed on {source.name}: {result.stderr.strip()}")
    made = sorted(set(out_dir.glob("*.wav")) - before)
    if not made:
        raise CleanError(f"DeepFilterNet wrote no file for {source.name}")
    target = out_dir / f"{source.stem}.clean.wav"
    made[0].replace(target)
    return target
