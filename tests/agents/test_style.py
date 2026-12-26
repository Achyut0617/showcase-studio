import json
import os

import pytest

from showcase.agents.demo.stage import DEMO_SCRIPT, PlanDemoStage
from showcase.agents.preview_bundle import PREVIEW_SCHEMA_VERSION
from showcase.agents.style import GUIDE, PROFILE, ResearchStyleStage
from showcase.core.job import Job


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.delenv("SHOWCASE_STYLE_REFERENCE", raising=False)
    job = Job.create(str(tmp_path / "clock"), tmp_path / "jobs")
    (job.path / "ingest.json").write_text(json.dumps({
        "source": job.source, "files": [{"path": "main.py"}],
    }), "utf-8")
    (job.path / "code_map.json").write_text(json.dumps({
        "summary": {"dependency_edges": 1, "entry_points": [{"path": "main.py"}]},
        "dependencies": [{"from": "main.py", "to": "clock.py"}],
    }), "utf-8")
    (job.path / "run_report.json").write_text(json.dumps({
        "simulated": True,
        "steps": [{"kind": "run", "command": "python main.py", "seconds": 7.4}],
    }), "utf-8")
    return job


def reference(folder, timings):
    folder.mkdir()
    report = {"schema_version": PREVIEW_SCHEMA_VERSION, "shots": [
        {"kind": kind, "seconds": seconds, "text": "PRIVATE", "chapter": "PRIVATE",
         "simulated": False, "missing": False} for kind, seconds in timings
    ]}
    path = folder / "review.json"
    path.write_text(json.dumps(report), "utf-8")
    return path


def plan(job, limit=120):
    PlanDemoStage(max_seconds=limit).run(job)
    return json.loads((job.path / DEMO_SCRIPT).read_text("utf-8"))


def test_repository_guide_changes_chapter_order_and_cut_priority(job):
    assert plan(job)["chapters"][1]["id"] == "run"  # pre-profile job
    ResearchStyleStage().run(job)
    assert (job.path / "logs/research_style.log").exists()
    assert "architecture" in (job.path / GUIDE).read_text("utf-8")
    assert plan(job)["chapters"][1]["id"] == "architecture"
    short = plan(job, 15)
    assert short["total_seconds"] <= 15
    assert short["chapters"][1]["id"] == "architecture"
    assert any(cut["chapter"] == "run" for cut in short["dropped"])


def test_references_guide_pacing_and_order_without_copying_or_changing_run(job, tmp_path,
                                                                          monkeypatch):
    a = reference(tmp_path / "PRIVATE", [("title", 5), ("code", 6), ("diagram", 90)])
    b = reference(tmp_path / "second", [("code", 8), ("code", 80)])
    monkeypatch.setenv("SHOWCASE_STYLE_REFERENCE", os.pathsep.join([str(a), str(b.parent)]))
    ResearchStyleStage().run(job)
    monkeypatch.delenv("SHOWCASE_STYLE_REFERENCE")  # resume uses the saved settings
    result = plan(job)
    assert [c["id"] for c in result["chapters"]][:2] == ["intro", "entry"]
    first = {c["id"]: c["shots"][0] for c in result["chapters"]}
    assert first["entry"]["seconds"] == 8
    assert first["architecture"]["seconds"] == 15
    assert first["intro"]["seconds"] == 5
    assert first["run"]["seconds"] == 7.4
    assert first["run"]["simulated"] and result["simulated"]
    for path in (GUIDE, PROFILE, DEMO_SCRIPT, "logs/research_style.log"):
        assert "PRIVATE" not in (job.path / path).read_text("utf-8")


def test_tied_openings_use_code_map(job, monkeypatch, tmp_path):
    a = reference(tmp_path / "first", [("terminal", 10)])
    b = reference(tmp_path / "second", [("code", 2)])
    monkeypatch.setenv("SHOWCASE_STYLE_REFERENCE", os.pathsep.join([str(a), str(b)]))
    ResearchStyleStage().run(job)
    profile = json.loads((job.path / PROFILE).read_text("utf-8"))
    assert profile["lead"] == "architecture" and profile["code_seconds"] == 5


@pytest.mark.parametrize("timings", [[], [("code", 0)], [("unknown", 5)]])
def test_invalid_reference_stops_with_the_setting_name(job, monkeypatch, tmp_path, timings):
    ref = reference(tmp_path / "bad", timings)
    monkeypatch.setenv("SHOWCASE_STYLE_REFERENCE", str(ref))
    with pytest.raises(ValueError, match="SHOWCASE_STYLE_REFERENCE"):
        ResearchStyleStage().run(job)
    assert not (job.path / PROFILE).exists()


@pytest.mark.parametrize("field, value", [
    ("lead", "bad"), ("title_min", True), ("diagram_seconds", 88), ("code_seconds", float("nan")),
])
def test_invalid_saved_profile_is_rejected(job, field, value):
    ResearchStyleStage().run(job)
    path = job.path / PROFILE
    profile = json.loads(path.read_text("utf-8"))
    path.write_text(json.dumps({**profile, field: value}), "utf-8")
    with pytest.raises(ValueError, match=PROFILE):
        plan(job)
