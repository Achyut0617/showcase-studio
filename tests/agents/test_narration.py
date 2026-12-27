import json

from showcase.agents.captions import captions
from showcase.agents.timeline import _line
from showcase.cli import main


def test_captions_escape_markup_and_preserve_boundaries():
    rows = [{"seconds": 3600.125, "text": "<main> & test"}, {"seconds": 2, "text": "Next"}]
    srt = captions(rows)
    assert "&lt;main&gt; &amp; test" in srt
    assert "01:00:00,125 --> 01:00:02,125" in srt
    vtt = captions(rows, web=True)
    assert vtt.startswith("WEBVTT\n\n")
    assert "01:00:00.125 --> 01:00:02.125" in vtt


def test_pipeline_creates_draft(tmp_path, sample_source):
    jobs = tmp_path / "jobs"
    assert main(["run", sample_source, "--jobs-dir", str(jobs), "--until", "write_script"]) == 0
    draft = next(jobs.iterdir()) / "narration"
    rows = json.loads((draft / "timeline.json").read_text())
    assert rows and all(row["seconds"] >= 2 for row in rows)
    assert (draft / "script.txt").read_text(encoding="utf-8").startswith("1.")
    assert (draft / "draft.vtt").read_text(encoding="utf-8").startswith("WEBVTT")
    assert (draft / "draft.srt").read_text(encoding="utf-8").count(" --> ") == len(rows)


def test_export_needs_record(tmp_path, sample_source, capsys):
    jobs = tmp_path / "jobs"
    assert main(["run", sample_source, "--jobs-dir", str(jobs), "--until", "analyze"]) == 0
    assert main(["export", str(next(jobs.iterdir()))]) == 2
    assert "record stage" in capsys.readouterr().err


def test_small_project_diagram_narrates_counts_and_only_visible_arrows():
    diagram = {"kind": "diagram", "what": "how the modules import each other"}
    plan = {"project": "Example"}
    summary = {"modules": 2, "dependency_edges": 1}
    text = _line(diagram, plan, {"summary": summary})
    assert "2 modules and 1 import." in text and "arrow" in text
    summary = {"modules": 1, "dependency_edges": 0}
    text = _line(diagram, plan, {"summary": summary})
    assert text == "The code map tracks 1 module and 0 imports."


def test_narrate_a_single_importing_module():
    shot = {"kind": "code", "path": "clock.js", "what": "clock.js, used by many modules"}
    code_map = {"modules": {"clock.js": {"used_by": ["index.js"]}}}
    assert _line(shot, {"project": "Clock"}, code_map).startswith("One module imports clock.js.")
