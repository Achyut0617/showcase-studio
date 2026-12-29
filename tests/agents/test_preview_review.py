import json

import pytest

from showcase.agents.preview_bundle import PREVIEW_ARTIFACTS, inventory
from showcase.agents.preview_review import read_preview


@pytest.fixture
def preview(tmp_path):
    for name in PREVIEW_ARTIFACTS:
        (tmp_path / name).write_bytes(b"local artifact")
    report = {
        "schema_version": 1,
        "artifacts": inventory(tmp_path),
        "voice": "silent",
        "simulated": True,
        "summary": {"shot_count": 3, "simulated_shot_count": 1, "duration_seconds": 6.08},
        "shots": [
            {"chapter": "Intro", "kind": "title", "text": "Welcome", "seconds": 2.0,
             "simulated": False, "missing": False},
            {"chapter": "Run", "kind": "terminal", "text": "Simulated. Run it", "seconds": 2.04,
             "simulated": True, "missing": False},
            {"chapter": "Run", "kind": "code", "text": "Read code", "seconds": 2.04,
             "simulated": False, "missing": False},
        ],
    }
    save_report(tmp_path, report)
    return tmp_path, report


def save_report(folder, report):
    (folder / "review.json").write_text(json.dumps(report), encoding="utf-8")


def test_read_uses_verified_report(preview):
    folder, report = preview
    assert read_preview(folder) == report
    (folder / "showcase.srt").write_text("edited")
    with pytest.raises(ValueError, match="showcase.srt"):
        read_preview(folder)


@pytest.mark.parametrize("change", [
    {"text": ""}, {"chapter": None}, {"kind": 1}, {"missing": True},
    {"simulated": "false"}, {"missing": None},
])
def test_review_shots_rejects_incomplete_metadata(preview, change):
    from showcase.agents.preview_review import review_shots

    _, report = preview
    report["shots"][1].update(change)
    with pytest.raises(ValueError, match="shot 2"):
        review_shots(report)


def test_review_shots_does_not_expose_clip_paths(preview):
    from showcase.agents.preview_review import review_shots

    _, report = preview
    report["shots"][0]["file"] = "/private/path"
    assert "file" not in review_shots(report)[0]


@pytest.mark.parametrize("seconds", [None, True, "2", -1, 0, float("nan"), float("inf"), 0.0001])
def test_review_shots_rejects_invalid_duration(preview, seconds):
    from showcase.agents.preview_review import review_shots

    _, report = preview
    report["shots"][1]["seconds"] = seconds
    with pytest.raises(ValueError, match="duration at shot 2"):
        review_shots(report)


def test_timestamps_match_subtitle_boundaries(preview):
    from showcase.agents.captions import captions, stamp
    from showcase.agents.preview_review import review_shots, timed_shots

    _, report = preview
    shots = timed_shots(review_shots(report))
    assert [(s["start_ms"], s["end_ms"]) for s in shots] == [
        (0, 2000), (2000, 4040), (4040, 6080),
    ]
    subtitle = captions(report["shots"], web=True)
    assert all(f'{stamp(s["start_ms"], ".")} --> {stamp(s["end_ms"], ".")}' in subtitle
               for s in shots)


def test_group_chapters_preserves_contiguous_ranges(preview):
    from showcase.agents.preview_review import chapters_for, review_shots, timed_shots

    _, report = preview
    shots = review_shots(report)
    shots.append(shots[0])
    groups = chapters_for(timed_shots(shots))
    assert [(c["title"], c["shot_count"], c["start_ms"], c["end_ms"]) for c in groups] == [
        ("Intro", 1, 0, 2000), ("Run", 2, 2000, 6080), ("Intro", 1, 6080, 8080),
    ]
    assert groups[1]["simulated_shot_count"] == 1


def test_inspect_preview_summarizes_verified_shots(preview):
    from showcase.agents.preview_review import inspect_preview

    folder, _ = preview
    summary = inspect_preview(folder)
    assert summary["duration_ms"] == 6080
    assert summary["shot_count"] == 3
    assert summary["simulated_shot_count"] == 1
    assert summary["voice"] == "silent"
    assert len(summary["chapters"]) == 2
    assert len(summary["shots"]) == 3


@pytest.mark.parametrize("change", [
    {"shot_count": True}, {"shot_count": 1}, {"simulated_shot_count": 0},
    {"duration_seconds": float("nan")}, {"duration_seconds": 3},
])
def test_inspect_rejects_inconsistent_summary(preview, change):
    from showcase.agents.preview_review import inspect_preview

    folder, report = preview
    report["summary"].update(change)
    save_report(folder, report)
    with pytest.raises(ValueError, match="summary disagrees"):
        inspect_preview(folder)


def test_inspect_command_text_and_json(preview, capsys):
    from showcase.cli import main

    folder, _ = preview
    assert main(["inspect-preview", str(folder)]) == 0
    out = capsys.readouterr().out
    assert "3 shots (1 simulated)" in out
    assert '00:00:02.000 - 00:00:06.080  "Run"' in out
    assert main(["inspect-preview", str(folder), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["duration_ms"] == 6080
    assert data["shots"][1]["simulated"] is True


def test_inspect_command_reports_corruption(preview, capsys):
    from showcase.cli import main

    folder, _ = preview
    (folder / "showcase.vtt").unlink()
    assert main(["inspect-preview", str(folder), "--json"]) == 2
    out = capsys.readouterr()
    assert not out.out
    assert "showcase.vtt" in out.err


def test_review_command_creates_page_and_never_overwrites(preview, capsys):
    from showcase.cli import main

    folder, _ = preview
    original = (folder / "review.json").read_bytes()
    assert main(["review-preview", str(folder)]) == 0
    assert "review page:" in capsys.readouterr().out
    page = folder / "review.html"
    assert "Run it" in page.read_text()
    page.write_text("manual review notes")
    assert main(["review-preview", str(folder)]) == 2
    assert "already exists" in capsys.readouterr().err
    assert page.read_text() == "manual review notes"
    assert (folder / "review.json").read_bytes() == original


def test_review_command_does_not_write_when_bundle_invalid(preview, capsys):
    from showcase.cli import main

    folder, _ = preview
    (folder / "showcase.mp4").write_bytes(b"changed")
    assert main(["review-preview", str(folder)]) == 2
    assert "showcase.mp4" in capsys.readouterr().err
    assert not (folder / "review.html").exists()



def test_summarize_review_matches_verified_file_report(preview):
    from showcase.agents.preview_review import inspect_preview, summarize_review

    folder, report = preview
    assert summarize_review(report) == inspect_preview(folder)
