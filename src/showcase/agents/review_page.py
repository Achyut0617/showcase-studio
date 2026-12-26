"""Render a local, dependency-free preview review page."""

from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile

from showcase.agents.captions import stamp
from showcase.agents.preview_review import inspect_preview

_STYLE = """
:root { color-scheme: dark; font: 16px/1.55 system-ui, sans-serif; background: #08131f;
        color: #eaf1fb; --accent: #60e3bf; --dim: #a7bbd2; --rule: #26394c; }
body { max-width: 70rem; margin: auto; padding: clamp(1rem, 4vw, 3rem); }
.brand { display: flex; align-items: center; gap: .7rem; color: var(--accent);
         text-transform: uppercase; font: 600 .8rem monospace; letter-spacing: .12em; }
.brand::before { content: ""; border: 7px solid transparent; border-left: 12px solid; }
.brand::after { content: ""; height: 1px; background: var(--rule); flex: 1; }
h1, h2 { letter-spacing: -.035em; line-height: 1.2; }
h1 { font-size: clamp(1.8rem, 5vw, 2.75rem); margin: .6em 0 .3em; }
h2 { margin-top: 1.6em; font-size: 1.4rem; }
p { color: var(--dim); margin: .6rem 0 1.2rem; }
video { display: block; width: 100%; max-height: 70vh; aspect-ratio: 16/9;
        background: #060e17; border-radius: .75rem; outline: 1px solid var(--rule); }
a { color: var(--accent); text-underline-offset: .22em; text-decoration-thickness: 1px; }
a:hover, a:focus-visible { color: white; }
.links { display: flex; gap: .6rem; flex-wrap: wrap; margin: 1rem 0; }
.links a { font-size: .9rem; padding: .5rem .9rem; border: 1px solid var(--rule);
           border-radius: .4rem; text-decoration: none; }
.links a:first-child { color: #092a25; background: var(--accent); font-weight: 650; }
.scroll { overflow-x: auto; border: 1px solid var(--rule); border-radius: .6rem; }
table { border-collapse: collapse; width: 100%; text-align: left; }
th, td { border-bottom: 1px solid var(--rule); padding: .85rem 1rem; vertical-align: top; }
th { background: #112233; color: var(--dim); font-size: .82rem; font-weight: 600; }
td { font-size: .92rem; overflow-wrap: break-word; min-width: 3rem; }
.shots td:nth-child(4) { min-width: 14rem; }
tr:last-child td { border: 0; }
tbody tr:hover { background: #102032; }
time { font: .86rem monospace; white-space: nowrap; }
.badge { color: #ffca86; font-weight: 600; }
.notice { border-left: 3px solid #ffbd66; padding: .7rem 1rem; font-size: .92rem;
          background: #142335; margin-top: 1.6rem; }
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
        label = "Simulated" if shot["simulated"] else "—"
        badge = ' class="badge"' if shot["simulated"] else ""
        shot_rows.append(
            f'<tr><td>{shot["number"]}</td><td>{_time_link(shot["start_ms"])}</td>'
            f'<td>{escape(shot["chapter"])} / {escape(shot["kind"])}</td>'
            f'<td>{escape(shot["text"])}</td><td{badge}>{label}</td></tr>'
        )
    labels = {"silent": "Silent", "espeak-ng": "Offline eSpeak NG", "xtts": "Personal XTTS"}
    narration = labels[review["voice"]]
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
<div class="brand">Showcase Studio / Private preview</div>
<h1>Walkthrough review</h1>
<p>{review["shot_count"]} shots &middot; {review["simulated_shot_count"]} simulated &middot;
   {review["duration_ms"] / 1000:.2f} seconds &middot; {narration}</p>
</header>
<main>
<video controls preload="metadata" src="showcase.mp4">
<track kind="captions" src="showcase.vtt" srclang="en" label="English" default>
Your browser cannot play this video.
</video>
<nav class="links"><a href="showcase.mp4">Open MP4</a>
<a href="showcase.srt">SRT captions</a>
<a href="showcase.vtt">WebVTT captions</a></nav>
<p>Timestamp links open the local video at that position where supported.
If the browser blocks local subtitles, use the transcript below.</p>
<p class="notice">File checksums were verified when this page was generated.
This is not content approval or proof of authenticity. Review all footage
for sensitive details and check any simulated shots before sharing.</p>
<h2>Chapters</h2>
<div class="scroll"><table><thead><tr><th scope="col">Chapter</th>
<th scope="col">Start</th><th scope="col">End</th><th scope="col">Shots</th>
<th scope="col">Simulated</th></tr></thead><tbody>{"".join(chapter_rows)}</tbody></table></div>
<h2>Shot transcript</h2>
<div class="scroll"><table class="shots"><thead><tr>
<th scope="col">Shot</th><th scope="col">Start</th>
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
