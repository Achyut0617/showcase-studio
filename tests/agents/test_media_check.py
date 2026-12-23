import json
from types import SimpleNamespace

import pytest

from showcase.agents import media_check


def _mock_probe(monkeypatch, *, width=1280, video_duration="4.0"):
    streams = [
        {"codec_type": "video", "codec_name": "h264", "width": width,
         "height": 720, "duration": video_duration},
        {"codec_type": "audio", "codec_name": "aac", "duration": "4.0"},
    ]
    result = SimpleNamespace(stdout=json.dumps({"streams": streams}))
    monkeypatch.setattr(media_check.subprocess, "run", lambda *args, **kwargs: result)


def test_wrong_resolution_is_rejected(monkeypatch, tmp_path):
    _mock_probe(monkeypatch, width=640)
    with pytest.raises(ValueError, match="Expected 1280x720 video"):
        media_check.inspect_video(tmp_path / "movie.mp4", 4)



@pytest.mark.parametrize("duration", [None, "", "N/A"])
def test_invalid_duration_identifies_the_stream(monkeypatch, tmp_path, duration):
    _mock_probe(monkeypatch, video_duration=duration)
    with pytest.raises(ValueError, match="invalid video stream duration"):
        media_check.inspect_video(tmp_path / "movie.mp4", 4)


def test_duplicate_stream_is_rejected(monkeypatch, tmp_path):
    result = SimpleNamespace(stdout=json.dumps({"streams": [
        {"codec_type": "video"}, {"codec_type": "video"},
    ]}))
    monkeypatch.setattr(media_check.subprocess, "run", lambda *args, **kwargs: result)
    with pytest.raises(ValueError, match="duplicate video stream"):
        media_check.inspect_video(tmp_path / "movie.mp4", 4)


@pytest.mark.parametrize("expected", [0, -1, float("nan"), float("inf")])
def test_invalid_planned_duration_is_rejected(tmp_path, expected):
    with pytest.raises(ValueError, match="Invalid planned duration"):
        media_check.inspect_video(tmp_path / "invalid.mp4", expected)
