"""Render a local, dependency-free preview review page."""

from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile

from showcase.agents.captions import stamp
from showcase.agents.preview_review import inspect_preview

_STYLE = """
:root { color-scheme: light dark; font-family: system-ui, sans-serif; }
body { max-width: 64rem; margin: auto; padding: 1.5rem; line-height: 1.5; }
video { width: 100%; background: #091421; border-radius: .5rem; }
a { color: inherit; text-decoration-thickness: .12em; }
table { border-collapse: collapse; width: 100%; text-align: left; }
th, td { border-bottom: 1px solid GrayText; padding: .5rem; vertical-align: top; }
time { font-variant-numeric: tabular-nums; white-space: nowrap; }
.badge { font-weight: 700; }
.notice { border: 2px solid GrayText; padding: .75rem; border-radius: .5rem; }
.scroll { overflow-x: auto; }
"""


def _time_link(ms: int) -> str:
    # The media fragment works independently of the embedded player's state.
    return f'<a href="showcase.mp4#t={ms / 1000:.3f}"><time>{stamp(ms, ".")}</time></a>'


def render_review(review: dict) -> str:
    chapter_rows = []
    for chapter in review["chapters"]:
        chapter_rows.append(
            f'<tr><td>{escape(chapter["title"])}</td>'
            f'<td>{_time_link(chapter["start_ms"])}</td>'
            f'<td><time>{stamp(chapter["end_ms"], ".")}</time></td>'
            f'<td>{chapter["shot_count"]}</td><td>{chapter["simulated_shot_count"]}</td></tr>'
        )
    shot_rows = []
    for shot in review["shots"]:
        label = "Simulated" if shot["simulated"] else "Not marked simulated"
        shot_rows.append(
            f'<tr><td>{shot["number"]}</td><td>{_time_link(shot["start_ms"])}</td>'
            f'<td>{escape(shot["chapter"])} / {escape(shot["kind"])}</td>'
            f'<td>{escape(shot["text"])}</td><td class="badge">{label}</td></tr>'
        )
    narration = "Silent" if review["voice"] == "silent" else "Offline eSpeak NG"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy"
 content="default-src 'none'; media-src 'self' file:; style-src 'unsafe-inline';
 base-uri 'none'; form-action 'none'">
<title>Showcase Studio | Private preview review</title>
<style>{_STYLE}</style>
</head>
<body>
<header>
<h1>Private preview review</h1>
<p>{review["shot_count"]} shots &middot; {review["simulated_shot_count"]} simulated &middot;
   {review["duration_ms"] / 1000:.2f} seconds &middot; {narration}</p>
<p class="notice">File checksums were verified when this page was generated.
This is not content approval or proof of authenticity. Review all footage
for sensitive details and check any simulated shots before sharing.</p>
</header>
<main>
<video controls preload="metadata" src="showcase.mp4">
<track kind="captions" src="showcase.vtt" srclang="en" label="English" default>
Your browser cannot play this video.
</video>
<p><a href="showcase.mp4">Open MP4</a> &middot; <a href="showcase.srt">SRT captions</a>
&middot; <a href="showcase.vtt">WebVTT captions</a></p>
<p>Timestamp links open the local video at that position where supported.
If the browser blocks local subtitles, use the transcript below.</p>
<h2>Chapters</h2>
<div class="scroll"><table><thead><tr><th scope="col">Chapter</th>
<th scope="col">Start</th><th scope="col">End</th><th scope="col">Shots</th>
<th scope="col">Simulated</th></tr></thead><tbody>{"".join(chapter_rows)}</tbody></table></div>
<h2>Shot transcript</h2>
<div class="scroll"><table><thead><tr><th scope="col">Shot</th><th scope="col">Start</th>
<th scope="col">Chapter / type</th><th scope="col">Narration</th>
<th scope="col">Simulation</th></tr></thead><tbody>{"".join(shot_rows)}</tbody></table></div>
</main>
</body>
</html>
"""



def write_review_page(folder: Path) -> Path:
    """Verify media, then create the page without overwriting an existing file."""
    content = render_review(inspect_preview(folder))
    path = folder / "review.html"
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(content)
        # Link only after the whole file is written; never follow or overwrite the destination.
        path.hardlink_to(temporary)
    except FileExistsError as exc:
        raise ValueError(
            "review.html already exists; move or remove it before regenerating",
        ) from exc
    except OSError as exc:
        raise ValueError(f"Could not create review page: {exc}") from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return path
