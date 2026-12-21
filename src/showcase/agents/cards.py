"""FFmpeg filters use fixed filenames so repository text stays outside filter syntax."""

import textwrap
from pathlib import Path


def card(folder: Path, row: dict, frame: str, number: int, count: int) -> str:
    flag = "SIMULATED" if row["simulated"] else row["kind"].upper()
    if row["missing"]:
        flag += " / MISSING CLIP"
    meta = f"SHOWCASE    /    {number:02d} of {count:02d}    /    {flag}"
    layers = ["drawbox=x=48:y=146:w=1184:h=408:color=0x142335:t=fill"]
    accent = "ffbd66" if row["simulated"] or row["missing"] else "60e3bf"
    for name, text, size, y, color in [
        ("meta", meta, 20, 34, accent),
        ("heading", textwrap.shorten(row["chapter"], 48), 36, 78, "f0f6fc"),
        ("body", frame or textwrap.fill(row["text"][:400], 72), 21, 172, "c6dbee"),
        ("caption", textwrap.fill(row["text"], 74, max_lines=3), 24, 584, "ffffff"),
    ]:
        (folder / f"{name}.txt").write_text(text, encoding="utf-8")
        layers.append(
            f"drawtext=font=monospace:textfile={name}.txt:expansion=none:"
            f"fontsize={size}:fontcolor=0x{color}:x=76:y={y}:line_spacing=6"
        )
    return ",".join(layers)
