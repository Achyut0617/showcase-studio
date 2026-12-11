"""Collect every usable clip into one dataset folder for the voice-cloning tool.

Only sessions whose consent take is confirmed (and unchanged) are exported, so a voice
model can only be built from recordings of someone who agreed to it on tape.

    <out>/wavs/<session>__<clip>.wav
    <out>/manifest.csv   file, seconds, snr_db, verdict, speaker, session, consent_sha256
    <out>/dataset.json   totals: clips, minutes, minutes per speaker, sessions left out
"""

from __future__ import annotations

import csv
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from showcase.voice_capture.quality import REDO, audio_files, check_file, to_wav
from showcase.voice_capture.session import consent_recorded, read_consent


@dataclass
class ExportResult:
    clips: int = 0
    seconds: float = 0.0
    skipped_sessions: list[str] = field(default_factory=list)  # no confirmed consent
    rejected: list[str] = field(default_factory=list)  # takes that need a re-take


def _sources(folder: Path) -> list[Path]:
    """Clips if the session was split, else takes; a cleaned copy replaces its original."""
    base = folder / "clips"
    if not (base.is_dir() and audio_files(base)):
        base = folder / "takes"
    files = audio_files(base) if base.is_dir() else []
    clean_dir = folder / "clean"
    out = []
    for f in files:
        cleaned = clean_dir / f"{f.stem}.clean.wav"
        out.append(cleaned if cleaned.is_file() else f)
    return out


def export_dataset(root: Path, out: Path, speaker: str | None = None) -> ExportResult:
    result = ExportResult()
    wavs = Path(out) / "wavs"
    wavs.mkdir(parents=True, exist_ok=True)
    rows = []
    for consent_file in sorted(Path(root).glob("*/consent.json")):
        folder = consent_file.parent
        record = read_consent(folder)
        if speaker and record.get("speaker") != speaker:
            continue
        if not consent_recorded(folder):
            result.skipped_sessions.append(folder.name)
            continue
        for src in _sources(folder):
            report = check_file(src)
            if report.verdict == REDO:
                result.rejected.append(f"{folder.name}/{src.name}")
                continue
            target = wavs / f"{folder.name}__{src.stem}.wav"
            if src.suffix.lower() == ".wav":
                shutil.copyfile(src, target)
            else:
                to_wav(src, wavs).replace(target)
            rows.append({"file": f"wavs/{target.name}", "seconds": report.seconds,
                         "snr_db": report.snr_db, "verdict": report.verdict,
                         "speaker": record.get("speaker", ""), "session": folder.name,
                         "consent_sha256": record.get("sha256", "")})
            result.clips += 1
            result.seconds += report.seconds
    with (Path(out) / "manifest.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["file", "seconds", "snr_db", "verdict",
                                                "speaker", "session", "consent_sha256"])
        writer.writeheader()
        writer.writerows(rows)
    per_speaker: dict[str, float] = {}
    for row in rows:
        per_speaker[row["speaker"]] = per_speaker.get(row["speaker"], 0.0) + row["seconds"]
    summary = {
        "clips": result.clips,
        "minutes": round(result.seconds / 60, 2),
        "speakers": {name: round(sec / 60, 2) for name, sec in sorted(per_speaker.items())},
        "skipped_sessions": result.skipped_sessions,
        "rejected": result.rejected,
    }
    (Path(out) / "dataset.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False)
                                           + "\n", encoding="utf-8")
    return result
