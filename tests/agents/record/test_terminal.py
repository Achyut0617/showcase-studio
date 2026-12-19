import pytest

from showcase.agents.record.cast import Cast
from showcase.agents.record.terminal import MAX_TYPING_SECONDS, type_command


def screen(cast):
    return "".join(text for _, text in cast.events)


def test_prompt_then_the_command_one_key_at_a_time():
    cast = Cast()
    end = type_command(cast, 0, "npm start", cps=10)
    assert screen(cast) == "$ npm start\r\n"
    keys = [t for t, text in cast.events if len(text) == 1]
    assert keys == sorted(keys) and keys[1] - keys[0] == pytest.approx(0.1)
    assert end > cast.duration


def test_a_long_command_is_typed_faster():
    cast = Cast()
    end = type_command(cast, 1.0, "x" * 500)
    assert end - 1.0 < MAX_TYPING_SECONDS + 1


def test_a_bad_speed_is_refused():
    with pytest.raises(ValueError, match="above 0"):
        type_command(Cast(), 0, "ls", cps=0)


def test_output_is_spread_over_the_shot_and_held_at_the_end():
    from showcase.agents.record.terminal import HOLD_AT_END, print_lines
    cast = Cast()
    last = print_lines(cast, 2.0, ["a", "b", "c", "d"], until=10.0)
    times = [t for t, _ in cast.events]
    assert times[0] == 2.0 and times == sorted(times)
    assert last <= 10.0 - HOLD_AT_END
    assert "".join(x for _, x in cast.events) == "a\r\nb\r\nc\r\nd\r\n"


def test_no_lines_and_no_time_left():
    from showcase.agents.record.terminal import print_lines
    cast = Cast()
    assert print_lines(cast, 3.0, [], until=9.0) == 3.0 and cast.events == []
    print_lines(cast, 3.0, ["x", "y"], until=3.5)  # all at once rather than past the end
    assert {t for t, _ in cast.events} == {3.0}


STEP = {"command": "npm test", "kind": "test", "status": "ok", "exit_code": 0, "seconds": 3.2,
        "stdout_tail": "PASS app.test.js\nTests: 4 passed\n", "stderr_tail": ""}


def test_a_clip_replays_the_captured_output():
    from showcase.agents.record.terminal import terminal_clip
    cast = terminal_clip("npm test", STEP, seconds=8.0)
    text = screen(cast)
    assert text.startswith("$ npm test\r\n")
    assert "PASS app.test.js\r\nTests: 4 passed\r\n[exit 0]\r\n" in text
    assert cast.duration <= 8.0 and cast.title == "npm test"


@pytest.mark.parametrize("status, code, expect", [
    ("failed", 2, "[failed with exit code 2]"),
    ("still_running", None, "[still running when"),
    ("timeout", 124, "[stopped at the time limit]"),
])
def test_how_the_step_ended_is_the_last_line(status, code, expect):
    from showcase.agents.record.terminal import terminal_clip
    step = {**STEP, "status": status, "exit_code": code, "stderr_tail": "boom"}
    text = screen(terminal_clip("npm test", step, seconds=8.0))
    assert "boom\r\n" in text and expect in text


def test_a_simulated_clip_is_labelled_from_the_first_frame_and_shows_no_output():
    from showcase.agents.record.terminal import SIMULATED_BANNER, simulated_clip
    cast = simulated_clip("npm start", "Docker is not installed", seconds=6.0)
    first_t, first = cast.events[0]
    assert first_t == 0.0 and first.startswith(SIMULATED_BANNER)
    text = screen(cast)
    assert "# why: Docker is not installed" in text and "$ npm start" in text
    assert "[exit" not in text and "not run" in text
    assert "simulated" in cast.title


def test_the_screen_fits_the_output_within_limits():
    from showcase.agents.record.terminal import MAX_HEIGHT, MAX_WIDTH, fit_screen
    assert fit_screen(["short"])[:2] == (80, 10)
    width, height, lines = fit_screen(["a" * 100, "\tb"] + ["x"] * 50)
    assert width == 100 and height == MAX_HEIGHT and lines[1] == "    b"
    width, _, lines = fit_screen(["y" * 300])
    assert width == MAX_WIDTH and len(lines[0]) == MAX_WIDTH and lines[0].endswith("\u2026")


def test_a_clip_is_sized_to_its_output():
    from showcase.agents.record.terminal import terminal_clip
    step = {**STEP, "stdout_tail": "z" * 95}
    cast = terminal_clip("npm test", step, seconds=8.0)
    assert cast.width == 95


def test_clips_last_as_long_as_their_shot():
    from showcase.agents.record.terminal import simulated_clip, terminal_clip
    assert terminal_clip("npm test", STEP, seconds=8.0).duration == 8.0
    assert simulated_clip("npm start", None, seconds=6.0).duration == 6.0


def test_a_secret_in_a_hand_edited_command_is_masked():
    from showcase.agents.record.terminal import simulated_clip, terminal_clip
    key = "ghp_" + "a" * 36
    for cast in (terminal_clip(f"curl -H 'token {key}' x", STEP, seconds=8.0),
                 simulated_clip(f"export T={key}", f"needs {key}", seconds=6.0)):
        text = screen(cast) + cast.title
        assert key not in text and "[REDACTED]" in text
