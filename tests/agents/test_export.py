import json
import shutil

import pytest

from showcase.agents.cards import card
from showcase.agents.media_check import inspect_video
from showcase.cli import main


def test_filter_keeps_source_text_out_of_commands(tmp_path):
    row = dict(simulated=True, kind="terminal", chapter="Build", text="100%", missing=False)
    frame = "untrusted: '[data]' %{}"
    filters = card(tmp_path, row, frame, 1, 3)
    assert frame not in filters
    assert (tmp_path / "body.txt").read_text() == frame
    assert "SIMULATED" in (tmp_path / "meta.txt").read_text()


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
                    reason="needs FFmpeg")
def test_silent_export(tmp_path, sample_source, capsys):
    jobs = tmp_path / "jobs"
    assert main(["run", sample_source, "--jobs-dir", str(jobs), "--until", "record"]) == 0
    job = next(jobs.iterdir())
    capsys.readouterr()
    assert main(["export", str(job), "--silent", "--check", "--json"]) == 0
    estimate = json.loads(capsys.readouterr().out)
    assert not list((job / "video").iterdir())
    assert main(["export", str(job), "--silent"]) == 0
    folder, = (job / "video").glob("preview-*")
    report = json.loads((folder / "review.json").read_text())
    assert report["schema_version"] == 1
    assert report["voice"] == "silent"
    seconds = sum(row["seconds"] for row in report["shots"])
    assert report["summary"]["shot_count"] == estimate["shot_count"] == len(report["shots"])
    assert main(["verify-preview", str(folder)]) == 0
    capsys.readouterr()
    assert main(["inspect-preview", str(folder), "--json"]) == 0
    inspection = json.loads(capsys.readouterr().out)
    assert inspection["shot_count"] == len(report["shots"])
    assert inspection["duration_ms"] == round(seconds * 1000)
    assert inspection["simulated_shot_count"] == report["summary"]["simulated_shot_count"]
    assert inspection["shots"][-1]["end_ms"] == inspection["duration_ms"]
    assert main(["review-preview", str(folder)]) == 0
    page = (folder / "review.html").read_text(encoding="utf-8")
    assert "Private preview review" in page
    assert 'src="showcase.mp4"' in page
    assert 'src="showcase.vtt"' in page
    assert "Shot transcript" in page
    assert main(["verify-preview", str(folder)]) == 0
    assert report["summary"]["duration_seconds"] == pytest.approx(seconds)
    streams = inspect_video(folder / "showcase.mp4", seconds)
    assert streams["video"]["width"] == 1280
    assert (folder / "showcase.srt").is_file()
    assert (folder / "showcase.vtt").is_file()
    assert not (job / "publish/approval.json").exists()
