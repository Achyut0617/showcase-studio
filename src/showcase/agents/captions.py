"""Caption formats share cue boundaries, including after speech stretches a shot."""

import html


def stamp(ms: int, separator: str) -> str:
    seconds, millis = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}{separator}{millis:03}"


def captions(rows: list[dict], *, web: bool = False) -> str:
    sep = "." if web else ","
    blocks = ["WEBVTT"] if web else []
    start = 0
    for i, row in enumerate(rows, 1):
        end = start + round(row["seconds"] * 1000)
        cue = f"{stamp(start, sep)} --> {stamp(end, sep)}"
        text = html.escape(" ".join(row["text"].split()), quote=False)
        blocks.append(f"{i}\n{cue}\n{text}")
        start = end
    return "\n\n".join(blocks) + "\n"
