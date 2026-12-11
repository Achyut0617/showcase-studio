import json
import shutil
from datetime import date

import pytest

from showcase.cli import main
from showcase.voice_capture import clean as clean_mod
from showcase.voice_capture.session import new_session


def test_voice_new_creates_a_session(tmp_path, capsys):
    rc = main(["voice", "new", "--name", "Achyut Yesare", "--project", "Revivo",
               "--minutes", "3", "--dir", str(tmp_path)])
    assert rc == 0
    folder = next(tmp_path.iterdir())
    assert folder.name.startswith("achyut-yesare-") and folder.name.endswith("-part1")
    assert (folder / "takes").is_dir()
    consent = json.loads((folder / "consent.json").read_text(encoding="utf-8"))
    assert consent["speaker"] == "Achyut Yesare" and "pending" in consent["status"]
    assert "script.md" in capsys.readouterr().out


def test_voice_new_will_not_overwrite(tmp_path):
    new_session(tmp_path, "A", today=date(2026, 12, 9))
    with pytest.raises(FileExistsError):
        new_session(tmp_path, "A", today=date(2026, 12, 9))


def test_voice_check_saves_quality_into_the_session(tmp_path, capsys):
    from tests.voice_capture.conftest import write_wav

    folder = new_session(tmp_path, "A", minutes=1, today=date(2026, 12, 9))
    write_wav(folder / "takes" / "t1.wav")
    write_wav(folder / "takes" / "t2.wav", noise=0.08)
    rc = main(["voice", "check", str(folder / "takes")])
    out = capsys.readouterr().out
    assert rc == 1  # one take needs redoing
    assert "1/2 takes usable" in out
    assert "(1 good, 0 usable, 1 redo)" in out
    saved = json.loads((folder / "quality.json").read_text())
    assert [t["verdict"] for t in saved["takes"]] == ["good", "redo"]


def test_voice_check_bad_path_is_an_error(tmp_path, capsys):
    assert main(["voice", "check", str(tmp_path / "nope.wav")]) == 2
    assert "no such file" in capsys.readouterr().err


def test_voice_clean_without_deepfilternet_says_how_to_install(tmp_path, capsys, monkeypatch):
    from tests.voice_capture.conftest import write_wav

    monkeypatch.setattr(clean_mod, "find_deepfilter", lambda: None)
    write_wav(tmp_path / "t.wav")
    assert main(["voice", "clean", str(tmp_path / "t.wav")]) == 2
    assert "voice-clean" in capsys.readouterr().err


def test_clean_file_renames_the_output(tmp_path, monkeypatch):
    from tests.voice_capture.conftest import write_wav

    src = write_wav(tmp_path / "take.wav")
    monkeypatch.setattr(clean_mod, "find_deepfilter", lambda: "deepFilter")

    class Done:
        returncode, stderr = 0, ""

    def fake_run(cmd, **kw):
        shutil.copy(cmd[1], f"{cmd[3]}/take_DeepFilterNet3.wav")
        return Done()

    out = clean_mod.clean_file(src, tmp_path / "clean", runner=fake_run)
    assert out.name == "take.clean.wav" and out.is_file()


def test_voice_clean_empty_folder_says_so(tmp_path, capsys):
    assert main(["voice", "clean", str(tmp_path)]) == 1
    assert "no recordings" in capsys.readouterr().out


def test_voice_check_json(tmp_path, capsys):
    from tests.voice_capture.conftest import write_wav

    write_wav(tmp_path / "t1.wav")
    assert main(["voice", "check", str(tmp_path), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["usable"] == data["total"] == 1
    assert data["takes"][0]["verdict"] == "good" and data["saved"] is None
    assert data["verdicts"]["good"] == 1 and data["verdicts"]["redo"] == 0


def test_clean_file_refuses_a_missing_recording(tmp_path, monkeypatch):
    monkeypatch.setattr(clean_mod, "find_deepfilter", lambda: "deepFilter")
    with pytest.raises(clean_mod.CleanError, match="no such recording"):
        clean_mod.clean_file(tmp_path / "gone.wav", tmp_path / "clean")


def test_clean_file_refuses_a_phone_format_it_cannot_read(tmp_path, monkeypatch):
    take = tmp_path / "take.m4a"
    take.write_bytes(b"not really audio")
    monkeypatch.setattr(clean_mod, "find_deepfilter", lambda: "deepFilter")
    with pytest.raises(clean_mod.CleanError, match="WAV only"):
        clean_mod.clean_file(take, tmp_path / "clean")


def test_clean_file_reports_a_deepfilternet_failure(tmp_path, monkeypatch):
    from tests.voice_capture.conftest import write_wav

    src = write_wav(tmp_path / "take.wav")
    monkeypatch.setattr(clean_mod, "find_deepfilter", lambda: "deepFilter")

    class Failed:
        returncode, stderr = 1, "model download failed\n"

    with pytest.raises(clean_mod.CleanError, match="model download failed"):
        clean_mod.clean_file(src, tmp_path / "clean", runner=lambda cmd, **kw: Failed())


def test_clean_file_reports_when_nothing_was_written(tmp_path, monkeypatch):
    from tests.voice_capture.conftest import write_wav

    src = write_wav(tmp_path / "take.wav")
    monkeypatch.setattr(clean_mod, "find_deepfilter", lambda: "deepFilter")

    class Done:
        returncode, stderr = 0, ""

    with pytest.raises(clean_mod.CleanError, match="wrote no file"):
        clean_mod.clean_file(src, tmp_path / "clean", runner=lambda cmd, **kw: Done())


def test_voice_check_redo_only_lists_just_the_retakes(tmp_path, capsys):
    from tests.voice_capture.conftest import write_wav

    write_wav(tmp_path / "good.wav")
    write_wav(tmp_path / "noisy.wav", noise=0.08)
    assert main(["voice", "check", str(tmp_path), "--redo-only"]) == 1
    out = capsys.readouterr().out
    assert "noisy.wav" in out and "good.wav" not in out
    assert "1/2 takes usable" in out


def test_voice_check_redo_only_json_keeps_full_totals(tmp_path, capsys):
    from tests.voice_capture.conftest import write_wav

    write_wav(tmp_path / "good.wav")
    write_wav(tmp_path / "noisy.wav", noise=0.08)
    main(["voice", "check", str(tmp_path), "--redo-only", "--json"])
    data = json.loads(capsys.readouterr().out)
    assert data["total"] == 2 and [t["verdict"] for t in data["takes"]] == ["redo"]
