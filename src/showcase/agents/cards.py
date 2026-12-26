"""FFmpeg filters use fixed filenames so repository text stays outside filter syntax."""

import json
import textwrap
from pathlib import Path

from showcase.agents.analyzer.stage import CODE_MAP_FILE


def diagram(root: Path) -> str:
    """Show a compact sample of real import relationships from the analysis."""
    path = root / CODE_MAP_FILE
    if not path.is_file():
        return ""

    def label(value: str) -> str:
        text = " ".join(value.split())
        return text if len(text) <= 36 else "…" + text[-35:]

    edges = json.loads(path.read_text(encoding="utf-8"))["dependencies"][:6]
    rows = [f"{label(e['from']):<36}   ->   {label(e['to'])}" for e in edges]
    return "\n\n".join(rows)


def card(folder: Path, row: dict, frame: str | None, number: int, count: int) -> str:
    flag = "SIMULATED" if row["simulated"] else row["kind"].upper()
    if row["missing"]:
        flag += " / MISSING CLIP"
    meta = f"SHOWCASE    /    {number:02d} of {count:02d}    /    {flag}"
    accent = "ffbd66" if row["simulated"] or row["missing"] else "60e3bf"
    layers = [
        "drawbox=x=48:y=146:w=1184:h=408:color=0x142335:t=fill",
        f"drawbox=x=48:y=146:w=4:h=408:color=0x{accent}:t=fill",
        "drawbox=x=48:y=684:w=1184:h=4:color=0x243b50:t=fill",
        f"drawbox=x=48:y=684:w={round(1184 * number / count)}:h=4:color=0x{accent}:t=fill",
    ]
    labels = [
        ("meta", meta, 20, 34, accent),
        ("heading", textwrap.shorten(row["chapter"], 48), 36, 78, "f0f6fc"),
    ]
    if row["kind"] == "title":
        title = textwrap.fill(row["text"], 40, max_lines=6)
        labels.append(("body", title, 42, "(700-text_h)/2", "f0f6fc"))
    else:
        if frame is None:
            layers.append("ass=playback.ass")
        else:
            body = frame or textwrap.fill(row["text"][:400], 72)
            labels.append(("body", body, 21, 172, "c6dbee"))
        caption = textwrap.fill(row["text"], 74, max_lines=3)
        labels.append(("caption", caption, 24, 584, "ffffff"))

    for name, text, size, y, color in labels:
        animation = ""
        if name == "body":
            # Ease titles and diagrams into position without shifting the shot clock.
            animation = ":alpha='min(1,t/0.24)'"
            y = f"{y}+16*pow(max(0,1-t/0.32),3)"
        # FFmpeg counts CR and LF separately on some platforms.
        (folder / f"{name}.txt").write_text(text, encoding="utf-8", newline="\n")
        layers.append(
            f"drawtext=font=monospace:textfile={name}.txt:expansion=none:"
            f"fontsize={size}:fontcolor=0x{color}:x=76:y='{y}':line_spacing=6{animation}"
        )
    return ",".join(layers)
