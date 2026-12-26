"""Playback of recorded text, from frame rounding to decoded video pixels."""

import json
import shutil
import subprocess
import wave

import pytest

from showcase.agents import encode
from showcase.agents.cards import card, diagram
from showcase.agents.media_check import inspect_video
from showcase.agents.record.cast import Cast
from showcase.agents.record.terminal import simulated_clip
from showcase.agents.snapshots import playback, screens, snapshot


def _shot(root, kind, cast):
    path = root / "clips" / f"{kind}.cast"
    path.parent.mkdir(exist_ok=True)
    path.write_text(cast.to_text(), encoding="utf-8")
    return dict(kind=kind, chapter="Demo", file=f"clips/{path.name}", text="Hello",
                seconds=2.0, simulated=kind == "terminal", missing=False)


def test_screens_quantize_to_frames_and_strip_ansi():
    cast = Cast()
    cast.write(0, "$ ")
    cast.write(0.01, "\x1b[94mte")
    cast.write(0.03, "st\x1b[0m")
    cast.write(0.28, "\nOK")
    cast.hold(5)
    assert screens(cast) == [(0, "$ "), (1, "$ test"), (7, "$ test\nOK")]


def test_code_file_stays_in_view_as_long_output_scrolls(tmp_path):
    cast = Cast()
    cast.write(0, "main.py\n")
    cast.write(1, "".join(f"line {i}\n" for i in range(20)) + "x" * 120)
    row = _shot(tmp_path, "code", cast)
    lines = snapshot(tmp_path, row).splitlines()
    assert len(lines) == 14 and lines[:2] == ["main.py", "line 8"]
    assert lines[-1] == "x" * 83 + "…"


@pytest.mark.parametrize("events", [
    [], [(0, "")], [(1, "one"), (0, "two")], [(0, None)], [(float("nan"), "bad")],
])
def test_invalid_output_is_not_a_blank_movie(events):
    with pytest.raises(ValueError, match="cast|Clip"):
        screens(Cast(events=events))


def test_playback_holds_last_screen_and_quotes_subtitle_controls(tmp_path):
    raw = r"{\pos(10,25)}\N"
    cast = Cast(events=[(0, "$ "), (1.004, raw + "\nDialogue: 0,not a cue")])
    row = _shot(tmp_path, "terminal", cast)
    assert playback(tmp_path, tmp_path, row, 1.0) == 2.04
    script = (tmp_path / "playback.ass").read_text(encoding="utf-8")
    assert raw not in script
    assert script.count("\nDialogue:") == 2
    assert "00:00:01.04,00:00:02.04" in script


def test_cast_outside_clips_is_refused(tmp_path):
    with pytest.raises(ValueError, match="inside clips"):
        playback(tmp_path, tmp_path, {"file": "other.cast"}, 2)


def test_diagram_uses_bounded_edges_and_single_line_feeds(tmp_path):
    edges = [{"from": f"src/{i}.py", "to": "lib.py"} for i in range(10)]
    path = tmp_path / "code_map.json"
    path.write_text(json.dumps({"dependencies": edges}), encoding="utf-8")
    content = diagram(tmp_path)
    assert "src/0.py" in content and content.count("lib.py") == 6
    row = dict(kind="diagram", text="Imports", chapter="Graph", simulated=False, missing=False)
    card(tmp_path, row, content, 1, 2)
    assert (tmp_path / "body.txt").read_bytes() == content.encode()


def test_prepared_voice_extends_the_shot_without_resynthesizing(tmp_path, monkeypatch):
    folder = tmp_path / "audio"
    folder.mkdir()
    with wave.open(str(folder / "1.wav"), "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        audio.writeframes(bytes(2 * 8000 * 3))
    commands = []
    monkeypatch.setattr(encode, "_ffmpeg", lambda cwd, args: commands.append(args))
    row = dict(kind="title", text="Hello", chapter="Intro", file=None, seconds=2.0,
               missing=False, simulated=False)
    encode.encode(tmp_path, tmp_path, [row], False, audio_dir=folder)
    assert row["seconds"] == 3.36
    assert str((folder / "1.wav").resolve()) in commands[0]


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
                    reason="needs FFmpeg")
def test_encoded_shots_reveal_text_in_the_video_body(tmp_path):
    terminal = simulated_clip("python -m pytest", None, 3)
    code = Cast(events=[(0, "main.py\n"), (0.5, "def main():\n"), (0.8, "    print('hello')")])
    rows = [_shot(tmp_path, "terminal", terminal), _shot(tmp_path, "code", code)]
    encode.encode(tmp_path, tmp_path, rows, True)
    inspect_video(tmp_path / "showcase.mp4", sum(r["seconds"] for r in rows))

    def lit_pixels(at):
        # Count visible text inside the panel only, excluding headings, progress and captions.
        pixels = subprocess.run([
            "ffmpeg", "-nostdin", "-loglevel", "error", "-ss", str(at), "-i", "showcase.mp4",
            "-frames:v", "1", "-vf", "crop=1120:380:76:162", "-pix_fmt", "gray",
            "-f", "rawvideo", "-",
        ], cwd=tmp_path, timeout=30, check=True, capture_output=True).stdout
        assert len(pixels) == 1120 * 380
        return sum(value > 128 for value in pixels)

    start = 0
    for row in rows:
        end = start + row["seconds"]
        assert lit_pixels(end - 0.2) > lit_pixels(start + 0.1) + 100
        start = end
    encode.join_parts(tmp_path, [2], "short.mp4")
    inspect_video(tmp_path / "short.mp4", rows[1]["seconds"])
