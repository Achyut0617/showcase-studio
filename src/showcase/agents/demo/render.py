"""demo_plan.md: the demo plan as a page the author can read and check before recording."""

from __future__ import annotations

_ICON = {"title": "Title card", "diagram": "Diagram", "code": "Code", "terminal": "Terminal"}


def _fmt(seconds) -> str:
    return f"{float(seconds):g}s"


def render_plan(data: dict) -> str:
    """Markdown for one demo script, chapter by chapter, with every cut listed."""
    lines = [f"# Demo plan: {data['project']}", "",
             f"About {_fmt(data['total_seconds'])} in {len(data['chapters'])} chapters."]
    if data.get("simulated"):
        why = data.get("simulated_reason") or "the run did not happen for real"
        lines += ["", f"> **Simulated run.** Terminal clips show predicted output, not a "
                      f"recording, and are labelled as such in the video. Why: {why}."]
    for i, ch in enumerate(data["chapters"], start=1):
        lines += ["", f"## {i}. {ch['title']} ({_fmt(ch['seconds'])})", "",
                  f"Goal: {ch['goal']}. From `{ch['source']}`.", ""]
        for shot in ch["shots"]:
            where = shot.get("path") or shot.get("command")
            label = _ICON.get(shot["kind"], shot["kind"])
            text = f"- **{label}**, {_fmt(shot.get('seconds', 0))}: {shot['what']}"
            if where and where != shot["what"]:
                text += f" (`{where}`)"
            if shot["kind"] == "terminal" and shot.get("simulated"):
                text += " _simulated_"
            lines.append(text)
            if "narration" in shot:
                lines.append("  - Narration: " + " ".join(shot["narration"].split()))
    if data.get("dropped"):
        lines += ["", "## Cut to fit", ""]
        lines += [f"- {d['chapter']}: {d['what']} ({d['why']})" for d in data["dropped"]]
    return "\n".join(lines) + "\n"
