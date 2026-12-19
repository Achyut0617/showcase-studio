import json

from showcase.agents.record.check import clip_problems
from showcase.agents.record.stage import RecordStage

from .conftest import plan, save


def test_freshly_recorded_clips_are_fine(job):
    save(job, plan(simulated=True))
    RecordStage().run(job)
    assert clip_problems(job.path) == []


def test_finds_missing_broken_short_and_unlabelled_clips(job):
    save(job, plan())
    RecordStage().run(job)
    m = json.loads((job.path / "clips.json").read_text())
    m["clips"][0]["simulated"] = True  # says simulated, but no label on screen
    m["clips"][1]["seconds"] = 99
    m["clips"].append({"file": "clips/gone.cast", "kind": "code", "seconds": 1})
    m["clips"].append({"file": "../../etc/passwd", "kind": "code", "seconds": 1})
    (job.path / "clips.json").write_text(json.dumps(m))
    found = clip_problems(job.path)
    assert any("label is not on screen" in p for p in found)
    assert any("says 99s" in p for p in found)
    assert sum("missing" in p for p in found) == 2


def test_no_manifest_or_broken_json(job):
    assert "record the clips first" in clip_problems(job.path)[0]
    (job.path / "clips.json").write_text("{")
    assert "not valid JSON" in clip_problems(job.path)[0]
