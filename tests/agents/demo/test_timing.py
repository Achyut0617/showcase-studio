from showcase.agents.demo.script import Chapter, DemoScript, Shot
from showcase.agents.demo.timing import (
    CODE_SECONDS,
    TERMINAL_MAX,
    TERMINAL_MIN,
    TITLE_MAX,
    TITLE_MIN,
    shot_seconds,
    time_script,
)


def test_titles_are_timed_by_reading_speed_within_limits():
    assert shot_seconds(Shot("title", "Hi")) == TITLE_MIN
    assert shot_seconds(Shot("title", "one two three four five six seven eight")) == 4.7
    assert shot_seconds(Shot("title", "word " * 60)) == TITLE_MAX


def test_terminal_uses_the_real_duration_within_limits():
    t = Shot("terminal", "start", command="npm start")
    assert shot_seconds(t, ran_for=0.2, kind="run") == TERMINAL_MIN
    assert shot_seconds(t, ran_for=9.3, kind="run") == 9.3
    assert shot_seconds(t, ran_for=240, kind="install") == TERMINAL_MAX
    assert shot_seconds(t, kind="install") == 5.0


def test_time_script_fills_every_shot():
    script = DemoScript("X", False, None, [
        Chapter("run", "Run", "g", 2, "run_report.json",
                [Shot("terminal", "start", command="npm start"),
                 Shot("terminal", "test", command="npm test")]),
        Chapter("entry", "Entry", "g", 4, "brief.json", [Shot("code", "main", path="a.py")]),
    ])
    report = {"steps": [{"command": "npm start", "kind": "run", "seconds": 7.04}],
              "plan": {"steps": [{"command": "npm test", "kind": "test"}]}}
    time_script(script, report)
    assert [s.seconds for c in script.chapters for s in c.shots] == [7.0, 8.0, CODE_SECONDS]
    assert script.total_seconds == 25.0
