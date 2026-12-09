import json
from datetime import date

import pytest

from showcase.voice_capture.quality import check_file
from showcase.voice_capture.session import new_session, save_quality, session_of
from tests.voice_capture.conftest import write_wav

DAY = date(2026, 12, 9)


def test_session_folder_holds_script_consent_and_takes(tmp_path):
    folder = new_session(tmp_path, "Achyut Yesare", ["Revivo"], minutes=2, today=DAY)
    assert folder.name == "achyut-yesare-20261209-part1"
    assert (folder / "takes").is_dir()
    assert "1. My name is Achyut Yesare" in (folder / "script.md").read_text(encoding="utf-8")
    script = json.loads((folder / "script.json").read_text(encoding="utf-8"))
    assert script["part"] == 1 and script["lines"][0]["kind"] == "consent"
    consent = json.loads((folder / "consent.json").read_text(encoding="utf-8"))
    assert consent["date"] == "2026-12-09"
    assert consent["consent_text"] == script["lines"][0]["text"]


def test_second_part_gets_its_own_folder(tmp_path):
    new_session(tmp_path, "A", minutes=2, today=DAY)
    two = new_session(tmp_path, "A", minutes=2, today=DAY, part=2)
    assert two.name.endswith("-part2")


def test_existing_session_is_never_overwritten(tmp_path):
    new_session(tmp_path, "A", today=DAY)
    with pytest.raises(FileExistsError):
        new_session(tmp_path, "A", today=DAY)


def test_devanagari_names_keep_their_letters(tmp_path):
    folder = new_session(tmp_path, "अच्युत", lang="mr", minutes=2, today=DAY)
    assert folder.name.startswith("अच्युत-")


def test_quality_is_saved_and_redo_takes_do_not_count(tmp_path):
    folder = new_session(tmp_path, "A", minutes=1, today=DAY)
    good = check_file(write_wav(folder / "takes" / "a.wav", seconds=6))
    bad = check_file(write_wav(folder / "takes" / "b.wav", noise=0.08))
    saved = json.loads(save_quality(folder, [good, bad]).read_text())
    assert saved["usable_minutes"] == 0.1
    assert len(saved["takes"]) == 2


def test_session_of_finds_the_folder_from_a_take(tmp_path):
    folder = new_session(tmp_path, "A", minutes=1, today=DAY)
    assert session_of(folder / "takes" / "a.wav") == folder
    assert session_of(tmp_path) is None
