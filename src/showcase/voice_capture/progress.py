"""How far each speaker is: usable minutes across all sessions against the goal."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from showcase.voice_capture.quality import audio_files
from showcase.voice_capture.session import consent_recorded, read_consent

GOAL_MINUTES = 30.0  # enough for a high-quality clone; instant clones need far less


@dataclass
class SessionProgress:
    folder: str
    speaker: str
    part: int
    consent: bool
    takes: int
    checked: int
    usable_minutes: float
    redo: int


@dataclass
class SpeakerProgress:
    speaker: str
    usable_minutes: float = 0.0
    sessions: list[SessionProgress] = field(default_factory=list)

    @property
    def consent(self) -> bool:
        return any(s.consent for s in self.sessions)

    def to_dict(self) -> dict:
        return {"speaker": self.speaker, "usable_minutes": round(self.usable_minutes, 2),
                "goal_minutes": GOAL_MINUTES, "consent": self.consent,
                "sessions": [asdict(s) for s in self.sessions]}


def session_progress(folder: Path) -> SessionProgress:
    consent = read_consent(folder)
    takes_dir = folder / "takes"
    takes = len(audio_files(takes_dir)) if takes_dir.is_dir() else 0
    usable, checked, redo = 0.0, 0, 0
    quality = folder / "quality.json"
    if quality.is_file():
        data = json.loads(quality.read_text(encoding="utf-8"))
        usable = float(data.get("usable_minutes", 0.0))
        checked = len(data.get("takes", []))
        redo = sum(1 for t in data.get("takes", []) if t.get("verdict") == "redo")
    try:
        part = int(json.loads((folder / "script.json").read_text(encoding="utf-8"))["part"])
    except (OSError, KeyError, ValueError):
        part = 1
    return SessionProgress(folder.name, consent.get("speaker", "?"), part,
                           consent_recorded(folder), takes, checked, usable, redo)


def progress(root: Path) -> list[SpeakerProgress]:
    speakers: dict[str, SpeakerProgress] = {}
    for consent_file in sorted(Path(root).glob("*/consent.json")):
        s = session_progress(consent_file.parent)
        entry = speakers.setdefault(s.speaker, SpeakerProgress(s.speaker))
        entry.sessions.append(s)
        entry.usable_minutes += s.usable_minutes
    return list(speakers.values())


def bar(minutes: float, goal: float = GOAL_MINUTES, width: int = 20) -> str:
    filled = min(width, int(round(width * minutes / goal))) if goal else width
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def format_progress(speakers: list[SpeakerProgress]) -> str:
    lines = []
    for sp in speakers:
        lines.append(f"{sp.speaker}  {bar(sp.usable_minutes)} "
                     f"{sp.usable_minutes:.1f} / {GOAL_MINUTES:.0f} min usable"
                     f"  consent: {'recorded' if sp.consent else 'NOT recorded'}")
        for s in sp.sessions:
            todo = []
            if s.takes > s.checked:
                todo.append(f"{s.takes - s.checked} take(s) not checked")
            if s.redo:
                todo.append(f"{s.redo} to re-take")
            note = f"  - {', '.join(todo)}" if todo else ""
            lines.append(f"   part {s.part}  {s.folder:<38} {s.takes:>3} takes  "
                         f"{s.usable_minutes:>5.1f} min{note}")
        if not sp.consent:
            lines.append("   next: record line 1, then: showcase voice consent <that take>")
        elif sp.usable_minutes < GOAL_MINUTES:
            lines.append(f"   next: about {GOAL_MINUTES - sp.usable_minutes:.0f} more minutes - "
                         f"showcase voice new --name \"{sp.speaker}\" --part "
                         f"{max(s.part for s in sp.sessions) + 1}")
        else:
            lines.append("   goal reached - ready for the voice clone")
    return "\n".join(lines)
