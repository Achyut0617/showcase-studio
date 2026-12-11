import csv
from datetime import date

from showcase.cli import main
from showcase.voice_capture.export import export_dataset
from showcase.voice_capture.session import confirm_consent, new_session
from tests.voice_capture.conftest import write_wav


def _session(root, name, day):
    folder = new_session(root, name, minutes=1, today=date(2026, 12, day))
    write_wav(folder / "takes" / "t1.wav", seconds=5)
    write_wav(folder / "takes" / "noisy.wav", noise=0.08)
    return folder


def test_only_consented_sessions_and_usable_takes_are_exported(tmp_path):
    ok = _session(tmp_path / "vs", "Achyut", 9)
    _session(tmp_path / "vs", "Other", 9)  # never confirmed consent
    confirm_consent(ok, ok / "takes" / "t1.wav")
    res = export_dataset(tmp_path / "vs", tmp_path / "ds")
    assert res.clips == 1 and res.skipped_sessions == ["other-20261209-part1"]
    assert res.rejected == ["achyut-20261209-part1/noisy.wav"]
    rows = list(csv.DictReader((tmp_path / "ds" / "manifest.csv").open(encoding="utf-8")))
    assert rows[0]["file"] == "wavs/achyut-20261209-part1__t1.wav"
    assert rows[0]["speaker"] == "Achyut" and len(rows[0]["consent_sha256"]) == 64
    assert (tmp_path / "ds" / rows[0]["file"]).is_file()


def test_clips_and_cleaned_copies_are_preferred(tmp_path):
    folder = _session(tmp_path / "vs", "A", 9)
    confirm_consent(folder, folder / "takes" / "t1.wav")
    write_wav(folder / "clips" / "t1-001.wav", seconds=4)
    write_wav(folder / "clean" / "t1-001.clean.wav", seconds=4, seed=3)
    export_dataset(tmp_path / "vs", tmp_path / "ds")
    names = [p.name for p in (tmp_path / "ds" / "wavs").iterdir()]
    assert names == ["a-20261209-part1__t1-001.clean.wav"]


def test_cli_export_reports_what_was_left_out(tmp_path, capsys):
    _session(tmp_path / "vs", "A", 9)
    rc = main(["voice", "export", "--dir", str(tmp_path / "vs"), "--out", str(tmp_path / "ds")])
    out = capsys.readouterr().out
    assert rc == 1 and "0 clips" in out and "consent not confirmed" in out


def test_export_writes_a_dataset_summary(tmp_path):
    import json

    ok = _session(tmp_path / "vs", "Achyut", 9)
    _session(tmp_path / "vs", "Other", 10)
    confirm_consent(ok, ok / "takes" / "t1.wav")
    export_dataset(tmp_path / "vs", tmp_path / "ds")
    summary = json.loads((tmp_path / "ds" / "dataset.json").read_text(encoding="utf-8"))
    assert summary["clips"] == 1
    assert set(summary["speakers"]) == {"Achyut"} and summary["speakers"]["Achyut"] > 0
    assert summary["skipped_sessions"] == ["other-20261210-part1"]
    assert summary["rejected"] == ["achyut-20261209-part1/noisy.wav"]


def test_cli_export_prints_minutes_per_speaker(tmp_path, capsys):
    ok = _session(tmp_path / "vs", "Achyut", 9)
    confirm_consent(ok, ok / "takes" / "t1.wav")
    rc = main(["voice", "export", "--dir", str(tmp_path / "vs"), "--out", str(tmp_path / "ds")])
    assert rc == 0
    assert "  Achyut: 0.1 minutes" in capsys.readouterr().out
