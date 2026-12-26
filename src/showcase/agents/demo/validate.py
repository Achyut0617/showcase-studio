"""Check a demo_script.json before later stages trust it.

The author may edit the plan by hand, so the recorder must not crash on a typo.
``problems`` lists every mistake in plain words; an empty list means it is fine.
"""

from __future__ import annotations

from showcase.agents.demo.script import SCRIPT_VERSION, SHOT_KINDS


def _shot_problems(where: str, shot) -> list[str]:
    if not isinstance(shot, dict):
        return [f"{where} must be an object"]
    out = []
    kind = shot.get("kind")
    if kind not in SHOT_KINDS:
        out.append(f"{where}: kind must be one of {', '.join(SHOT_KINDS)}, got {kind!r}")
    if not isinstance(shot.get("what"), str) or not shot["what"].strip():
        out.append(f"{where}: what must say what is on screen")
    if "narration" in shot and (not isinstance(shot["narration"], str)
                                or not shot["narration"].strip()):
        out.append(f"{where}: narration must be non-empty text")
    if kind == "code" and not isinstance(shot.get("path"), str):
        out.append(f"{where}: a code shot needs the file's path")
    if kind == "terminal" and not isinstance(shot.get("command"), str):
        out.append(f"{where}: a terminal shot needs its command")
    seconds = shot.get("seconds", 0)
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or seconds < 0:
        out.append(f"{where}: seconds must be a number of 0 or more")
    if "simulated" in shot and not isinstance(shot["simulated"], bool):
        out.append(f"{where}: simulated must be true or false")
    return out


def problems(data) -> list[str]:
    """Every way ``data`` is not a usable demo script."""
    if not isinstance(data, dict):
        return ["the demo script must be a JSON object"]
    out = []
    if data.get("version") != SCRIPT_VERSION:
        out.append(f"version must be {SCRIPT_VERSION}, got {data.get('version')!r}")
    if not isinstance(data.get("simulated"), bool):
        out.append("simulated must be true or false")
    chapters = data.get("chapters")
    if not isinstance(chapters, list) or not chapters:
        return [*out, "chapters must be a non-empty list"]
    ids = set()
    for i, ch in enumerate(chapters, start=1):
        where = f"chapter {i}"
        if not isinstance(ch, dict):
            out.append(f"{where} must be an object")
            continue
        cid = ch.get("id")
        if not isinstance(cid, str) or not cid:
            out.append(f"{where}: id is missing")
        elif cid in ids:
            out.append(f"{where}: id {cid!r} is used twice")
        else:
            ids.add(cid)
            where = f"chapter {cid!r}"
        shots = ch.get("shots")
        if not isinstance(shots, list) or not shots:
            out.append(f"{where}: shots must be a non-empty list")
            continue
        for j, shot in enumerate(shots, start=1):
            out.extend(_shot_problems(f"{where} shot {j}", shot))
    if data.get("simulated") is True:
        real = [f"chapter {c.get('id')!r}" for c in chapters if isinstance(c, dict)
                for s in c.get("shots") or [] if isinstance(s, dict)
                and s.get("kind") == "terminal" and s.get("simulated") is False]
        if real:  # a simulated run can never yield a clip marked as real output
            out.append(f"{real[0]}: the run was simulated, so its terminal shots must be too")
    return out
