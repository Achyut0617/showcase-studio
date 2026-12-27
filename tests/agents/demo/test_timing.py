from showcase.agents.demo.script import Chapter, DemoScript, Shot
from showcase.agents.demo.timing import (
    CODE_SECONDS,
    DEFAULT_MAX_SECONDS,
    TERMINAL_MAX,
    TERMINAL_MIN,
    TITLE_MAX,
    TITLE_MIN,
    fit_to_length,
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


def test_repeated_commands_keep_their_own_planned_roles():
    shots = [Shot("terminal", "check", command="make", step_kind=kind)
             for kind in ("run", "test")]
    script = DemoScript("X", True, "offline", [
        Chapter("run", "Run", "g", 2, "run_report.json", shots)])
    time_script(script)
    assert [s.seconds for s in shots] == [12.0, 8.0]


def _script():
    def ch(cid, prio, n):
        return Chapter(cid, cid, "g", prio, "brief.json",
                       [Shot("title", f"{cid}{i}", seconds=10) for i in range(n)])
    return DemoScript("X", False, None, [ch("intro", 1, 2), ch("run", 2, 2), ch("notable", 5, 2)])


def test_short_demos_are_left_alone():
    s = fit_to_length(_script(), max_seconds=DEFAULT_MAX_SECONDS)
    assert s.total_seconds == 60 and s.dropped == []


def test_cuts_start_with_the_least_important_chapter():
    s = fit_to_length(_script(), max_seconds=35)
    assert [c.id for c in s.chapters] == ["intro", "run"]
    assert [d["what"] for d in s.dropped] == ["notable1", "notable0", "run1"]
    assert s.total_seconds == 30


def test_the_intro_title_is_never_cut():
    s = fit_to_length(_script(), max_seconds=1)
    assert [(c.id, [x.what for x in c.shots]) for c in s.chapters] == [("intro", ["intro0"])]
