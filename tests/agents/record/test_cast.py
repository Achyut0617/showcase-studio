import json

import pytest

from showcase.agents.record.cast import Cast, read_cast


def test_header_then_one_line_per_event():
    cast = Cast(width=90, height=20, title="npm start")
    cast.write(0, "$ ")
    cast.write(0.5, "hello\n")
    lines = cast.to_text().splitlines()
    head = json.loads(lines[0])
    assert head["version"] == 2 and head["width"] == 90 and head["title"] == "npm start"
    assert json.loads(lines[1]) == [0, "o", "$ "]
    assert json.loads(lines[2]) == [0.5, "o", "hello\r\n"]


def test_time_never_goes_backwards():
    cast = Cast()
    cast.write(2.0, "a")
    cast.write(1.0, "b")
    assert [t for t, _ in cast.events] == [2.0, 2.0] and cast.duration == 2.0


def test_empty_text_adds_nothing_and_bad_input_is_refused():
    cast = Cast()
    cast.write(1, "")
    assert cast.events == [] and cast.duration == 0
    with pytest.raises(ValueError, match="0 or more"):
        cast.write(-1, "x")
    with pytest.raises(ValueError, match="positive size"):
        Cast(width=0)


def test_round_trip():
    cast = Cast(title="t")
    cast.write(0.25, "héllo\n")
    back = read_cast(cast.to_text())
    assert back.title == "t" and back.events == [(0.25, "héllo\r\n")]
    with pytest.raises(ValueError, match="asciicast"):
        read_cast('{"version": 1}\n')


def test_hold_keeps_the_last_frame_up():
    cast = Cast()
    cast.write(1.0, "x")
    cast.hold(5.0)
    cast.hold(2.0)  # never shortens
    assert cast.duration == 5.0 and cast.events[-1] == (5.0, "")
