from types import SimpleNamespace

import pytest

from showcase.agents import export


def test_silent_mode_does_not_require_speech_tool(monkeypatch):
    job = SimpleNamespace(status_of=lambda stage: "done")
    monkeypatch.setattr(export.shutil, "which", lambda name: name if name != "espeak-ng" else None)
    export.preview_prerequisites(job, silent=True)
    with pytest.raises(ValueError, match="espeak-ng"):
        export.preview_prerequisites(job, silent=False)



def test_missing_clip_error_names_affected_shots(monkeypatch, tmp_path):
    rows = [{"chapter": "Build", "missing": True}, {"chapter": "Run", "missing": False}]
    monkeypatch.setattr(export, "timeline", lambda root: rows)
    with pytest.raises(ValueError, match=r"Build \(shot 1\)"):
        export.preview_rows(tmp_path)



def test_preview_summary_counts_simulation_and_duration():
    rows = [{"seconds": 2.04, "simulated": True}, {"seconds": 2.08, "simulated": False}]
    assert export.summarize_rows(rows) == {
        "shot_count": 2,
        "simulated_shot_count": 1,
        "duration_seconds": 4.12,
    }



def test_preflight_does_not_create_preview(monkeypatch, tmp_path):
    job = SimpleNamespace(path=tmp_path, status_of=lambda stage: "done")
    monkeypatch.setattr(export.shutil, "which", lambda name: name)
    monkeypatch.setattr(export, "timeline", lambda root: [
        {"seconds": 2.0, "simulated": False, "missing": False},
    ])
    assert export.preflight_preview(job, silent=True)["shot_count"] == 1
    assert not (tmp_path / "video").exists()



def test_export_json_requires_check(capsys):
    from showcase.cli import main

    with pytest.raises(SystemExit) as exc:
        main(["export", "unused", "--json"])
    assert exc.value.code == 2
    assert "requires --check" in capsys.readouterr().err
