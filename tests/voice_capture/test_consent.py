from datetime import date

import pytest

from showcase.cli import main
from showcase.voice_capture.session import (
    ConsentError,
    confirm_consent,
    consent_recorded,
    new_session,
    read_consent,
)
from tests.voice_capture.conftest import write_wav

DAY = date(2026, 12, 9)


@pytest.fixture
def session(tmp_path):
    return new_session(tmp_path, "Achyut", minutes=1, today=DAY)


def test_consent_is_pending_until_confirmed(session):
    assert not consent_recorded(session)
    take = write_wav(session / "takes" / "take-01.wav")
    record = confirm_consent(session, take)
    assert record["status"] == "recorded" and record["take"] == "takes/take-01.wav"
    assert consent_recorded(session)


def test_swapping_the_consent_file_is_detected(session):
    take = write_wav(session / "takes" / "take-01.wav")
    confirm_consent(session, take)
    write_wav(take, seed=7)  # same name, different recording
    assert not consent_recorded(session)


def test_a_bad_take_cannot_hold_consent(session):
    take = write_wav(session / "takes" / "noisy.wav", noise=0.08)
    with pytest.raises(ConsentError, match="re-take"):
        confirm_consent(session, take)
    assert read_consent(session)["status"].startswith("pending")


def test_take_must_be_inside_the_session(session, tmp_path):
    outside = write_wav(tmp_path / "elsewhere.wav")
    with pytest.raises(ConsentError, match="inside"):
        confirm_consent(session, outside)


def test_cli_confirms_consent(session, capsys):
    take = write_wav(session / "takes" / "take-01.wav")
    assert main(["voice", "consent", str(take)]) == 0
    assert "consent recorded for Achyut" in capsys.readouterr().out
    assert main(["voice", "consent", str(session.parent / "x.wav")]) == 2
