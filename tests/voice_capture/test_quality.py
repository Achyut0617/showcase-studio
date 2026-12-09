import pytest

from showcase.voice_capture.quality import (
    GOOD,
    REDO,
    USABLE,
    AudioError,
    check_file,
    format_report,
    wav_files,
)


def test_clean_take_is_good(make_wav):
    r = check_file(make_wav())
    assert r.verdict == GOOD, r.problems
    assert r.snr_db > 40
    assert r.sample_rate == 48000 and r.channels == 1
    assert 3.9 < r.seconds < 4.1


def test_noisy_take_needs_redo_and_suggests_cleaning(make_wav):
    r = check_file(make_wav(noise=0.08))
    assert r.verdict == REDO
    assert any("background noise" in p for p in r.problems)
    assert any("voice clean" in t for t in r.tips)


def test_some_noise_is_usable(make_wav):
    r = check_file(make_wav(noise=0.02))
    assert r.verdict == USABLE, (r.snr_db, r.problems)


def test_clipping_is_caught(make_wav):
    r = check_file(make_wav(amp=1.6))
    assert r.verdict == REDO
    assert any("too loud" in p for p in r.problems)


def test_too_quiet_and_too_short(make_wav):
    quiet = check_file(make_wav("q.wav", amp=0.01, noise=0.00001))
    assert any("too quiet" in p for p in quiet.problems)
    short = check_file(make_wav("s.wav", seconds=1.0))
    assert any("long" in p for p in short.problems)


def test_low_sample_rate_is_rejected(make_wav):
    r = check_file(make_wav(rate=8000))
    assert r.verdict == REDO
    assert "44100" in " ".join(r.tips)


def test_stereo_and_24_bit_are_read(make_wav):
    r = check_file(make_wav(width=3, channels=2))
    assert r.channels == 2 and r.verdict == GOOD, r.problems


def test_not_a_wav_explains_how_to_convert(tmp_path):
    bad = tmp_path / "take.wav"
    bad.write_bytes(b"not audio")
    with pytest.raises(AudioError, match="ffmpeg"):
        check_file(bad)


def test_wav_files_lists_a_folder_sorted(make_wav, tmp_path):
    make_wav("b.wav", seconds=0.1)
    make_wav("a.wav", seconds=0.1)
    assert [p.name for p in wav_files(tmp_path)] == ["a.wav", "b.wav"]
    with pytest.raises(AudioError):
        wav_files(tmp_path / "missing")


def test_report_text_names_the_verdict(make_wav):
    assert format_report(check_file(make_wav())).startswith("GOOD")


def test_works_without_numpy(make_wav, monkeypatch):
    import sys

    path = make_wav(width=3, channels=2)
    with_numpy = check_file(path)
    monkeypatch.setitem(sys.modules, "numpy", None)  # makes `import numpy` fail
    without = check_file(path)
    assert without.verdict == with_numpy.verdict
    assert abs(without.snr_db - with_numpy.snr_db) < 0.5


def test_fast_and_plain_levels_agree_on_a_long_take(make_wav, monkeypatch):
    import sys

    from showcase.voice_capture import quality

    path = make_wav(seconds=20, noise=0.01)
    fast = quality.check_file(path)
    monkeypatch.setitem(sys.modules, "numpy", None)
    plain = quality.check_file(path)
    for key in ("peak_db", "speech_db", "noise_db", "snr_db", "speech_percent"):
        assert abs(getattr(fast, key) - getattr(plain, key)) < 0.2, key


@pytest.mark.parametrize("hz", [50, 60])
def test_mains_hum_is_named_with_a_tip(make_wav, hz):
    r = check_file(make_wav(hum_hz=hz, hum=0.01))
    assert r.hum_hz == hz
    assert any("hum" in p for p in r.problems)
    assert any("charger" in t for t in r.tips)


def test_no_hum_in_a_clean_take(make_wav):
    assert check_file(make_wav()).hum_hz == 0
    assert check_file(make_wav(noise=0.01)).hum_hz == 0


def test_hum_is_found_without_numpy_too(make_wav, monkeypatch):
    import sys

    path = make_wav(hum_hz=50, hum=0.01)
    monkeypatch.setitem(sys.modules, "numpy", None)
    assert check_file(path).hum_hz == 50


def test_dc_offset_is_flagged(make_wav):
    r = check_file(make_wav(dc=0.05))
    assert r.dc_offset == pytest.approx(0.05, abs=0.01)
    assert any("DC offset" in p for p in r.problems)
    assert check_file(make_wav()).dc_offset == pytest.approx(0, abs=0.005)
