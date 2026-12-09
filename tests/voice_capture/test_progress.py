import json
from datetime import date

from showcase.cli import main
from showcase.voice_capture.progress import bar, progress
from showcase.voice_capture.session import confirm_consent, new_session
from tests.voice_capture.conftest import write_wav


def _session(root, part, takes, noisy=0):
    folder = new_session(root, "Achyut", minutes=1, today=date(2026, 12, 8 + part), part=part)
    for i in range(takes):
        write_wav(folder / "takes" / f"t{i}.wav", seconds=6)
    for i in range(noisy):
        write_wav(folder / "takes" / f"n{i}.wav", noise=0.08)
    main(["voice", "check", str(folder / "takes")])
    return folder


def test_minutes_add_up_across_parts_and_redo_is_counted(tmp_path, capsys):
    one = _session(tmp_path, 1, takes=2, noisy=1)
    _session(tmp_path, 2, takes=3)
    confirm_consent(one, one / "takes" / "t0.wav")
    [sp] = progress(tmp_path)
    assert sp.consent and len(sp.sessions) == 2
    assert sp.usable_minutes == 0.2 + 0.3
    assert sp.sessions[0].redo == 1
    capsys.readouterr()
    assert main(["voice", "status", "--dir", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "0.5 / 30 min usable" in out and "1 to re-take" in out and "--part 3" in out


def test_missing_consent_is_the_first_next_step(tmp_path, capsys):
    folder = new_session(tmp_path, "Asha", minutes=1, today=date(2026, 12, 9))
    write_wav(folder / "takes" / "t0.wav")
    main(["voice", "status", "--dir", str(tmp_path)])
    out = capsys.readouterr().out
    assert "consent: NOT recorded" in out and "1 take(s) not checked" in out
    assert "voice consent" in out


def test_status_json_and_empty_folder(tmp_path, capsys):
    assert main(["voice", "status", "--dir", str(tmp_path)]) == 0
    assert "no voice sessions" in capsys.readouterr().out
    new_session(tmp_path, "A", minutes=1, today=date(2026, 12, 9))
    main(["voice", "status", "--dir", str(tmp_path), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert data[0]["goal_minutes"] == 30 and data[0]["consent"] is False


def test_bar():
    assert bar(15, 30, 10) == "[#####-----]"
    assert bar(99, 30, 4) == "[####]"
