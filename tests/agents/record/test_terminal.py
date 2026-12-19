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
