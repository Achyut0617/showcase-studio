import wave

import pytest

from showcase.cli import main
from showcase.voice_capture.split import clip_seconds, split_take
from tests.voice_capture.conftest import write_wav


def test_take_is_cut_at_pauses_into_3_to_15_second_clips(tmp_path):
    take = write_wav(tmp_path / "long.wav", seconds=40, speech_share=0.6)
    clips = split_take(take, tmp_path / "clips")
    lengths = [clip_seconds(c) for c in clips]
    assert len(clips) >= 3
    assert all(2.9 <= s <= 15.01 for s in lengths), lengths
    assert sum(lengths) > 35  # almost nothing lost
    assert clips[0].name == "long-001.wav"
    with wave.open(str(clips[0])) as w:
        assert w.getnchannels() == 1 and w.getsampwidth() == 2 and w.getframerate() == 48000


def test_speech_without_pauses_is_cut_at_the_maximum(tmp_path):
    take = write_wav(tmp_path / "rush.wav", seconds=32, speech_share=1.0, rate=16000)
    lengths = [clip_seconds(c) for c in split_take(take, tmp_path / "c", max_s=10)]
    assert max(lengths) <= 10.01 and len(lengths) >= 3


def test_bad_limits_are_refused(tmp_path):
    take = write_wav(tmp_path / "t.wav")
    with pytest.raises(ValueError):
        split_take(take, tmp_path, min_s=10, max_s=5)


def test_split_without_numpy_matches(tmp_path, monkeypatch):
    import sys

    take = write_wav(tmp_path / "t.wav", seconds=12, speech_share=0.6, rate=16000)
    fast = [clip_seconds(c) for c in split_take(take, tmp_path / "a")]
    monkeypatch.setitem(sys.modules, "numpy", None)
    plain = [clip_seconds(c) for c in split_take(take, tmp_path / "b")]
    assert fast == plain


def test_cli_split_writes_into_the_session(tmp_path, capsys):
    from datetime import date

    from showcase.voice_capture.session import new_session

    folder = new_session(tmp_path, "A", minutes=1, today=date(2026, 12, 9))
    write_wav(folder / "takes" / "t1.wav", seconds=20, speech_share=0.6)
    assert main(["voice", "split", str(folder / "takes")]) == 0
    assert "clips in" in capsys.readouterr().out
    assert len(list((folder / "clips").glob("t1-*.wav"))) >= 2


@pytest.mark.parametrize("pause", [0, -0.1, 3.0, 5.0])
def test_pause_must_be_positive_and_shorter_than_the_shortest_clip(tmp_path, pause):
    take = write_wav(tmp_path / "t.wav", seconds=10)
    with pytest.raises(ValueError, match="pause"):
        split_take(take, tmp_path / "clips", min_s=3.0, max_s=15.0, min_pause=pause)


def test_cli_split_pause_option_skips_gaps_shorter_than_it(tmp_path, capsys):
    take = write_wav(tmp_path / "takes" / "t1.wav", seconds=20, speech_share=0.6)  # 0.4 s gaps
    assert main(["voice", "split", str(take), "--out", str(tmp_path / "a")]) == 0
    assert main(["voice", "split", str(take), "--pause", "0.6",
                 "--out", str(tmp_path / "b")]) == 0
    default, strict = (len(list((tmp_path / d).glob("*.wav"))) for d in ("a", "b"))
    assert strict < default


def test_cli_split_bad_pause_is_an_error(tmp_path, capsys):
    take = write_wav(tmp_path / "t1.wav", seconds=10)
    assert main(["voice", "split", str(take), "--pause", "5"]) == 2
    assert "pause" in capsys.readouterr().err
