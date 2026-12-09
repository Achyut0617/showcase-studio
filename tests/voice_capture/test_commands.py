import json
from datetime import date

import pytest

from showcase.cli import main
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
    saved = json.loads((folder / "quality.json").read_text())
    assert [t["verdict"] for t in saved["takes"]] == ["good", "redo"]


def test_voice_check_bad_path_is_an_error(tmp_path, capsys):
    assert main(["voice", "check", str(tmp_path / "nope.wav")]) == 2
    assert "no such file" in capsys.readouterr().err
