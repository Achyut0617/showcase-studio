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


def _terminal_script(*shots):
    return DemoScript("X", False, None, [
        Chapter("intro", "Intro", "g", 1, "brief.json", [Shot("title", "X", seconds=3)]),
        Chapter("run", "Run", "g", 2, "run_report.json", list(shots)),
    ])


def test_fit_keeps_start_and_test_in_order_before_install():
    s = _terminal_script(
        Shot("terminal", "setup", command="npm install", step_kind="install", seconds=5),
        Shot("terminal", "start", command="npm start", step_kind="run", seconds=12),
        Shot("terminal", "check", command="npm test", step_kind="test", seconds=8),
    )
    fit_to_length(s, 23)
    assert [x.command for x in s.chapters[1].shots] == ["npm start", "npm test"]
    fit_to_length(s, 15)
    assert [x.command for x in s.chapters[1].shots] == ["npm start"]
    assert [d["what"] for d in s.dropped] == ["setup", "check"]


def test_fit_prefers_real_output_and_keeps_the_first_of_equal_runs():
    s = _terminal_script(
        Shot("terminal", "failed", step_kind="run", seconds=5, simulated=True),
        Shot("terminal", "started", step_kind="run", seconds=5),
        Shot("terminal", "also started", step_kind="run", seconds=5),
    )
    fit_to_length(s, 8)
    assert [(x.what, x.simulated) for x in s.chapters[1].shots] == [("started", False)]


def test_fit_uses_time_left_by_an_oversized_command():
    s = _terminal_script(
        Shot("terminal", "setup", step_kind="install", seconds=4),
        Shot("terminal", "start", step_kind="run", seconds=15),
        Shot("terminal", "check", step_kind="test", seconds=8),
    )
    fit_to_length(s, 15)
    assert s.total_seconds == 15
    assert [shot.what for shot in s.chapters[1].shots] == ["setup", "check"]
    assert [d["what"] for d in s.dropped] == ["start"]


def test_a_real_install_does_not_mask_a_simulated_start():
    s = _terminal_script(
        Shot("terminal", "setup", step_kind="install", status="ok", seconds=4),
        Shot("terminal", "start", step_kind="run", status="failed", simulated=True, seconds=12),
    )
    fit_to_length(s, 15)
    start, = s.chapters[1].shots
    assert start.step_kind == "run" and start.status == "failed" and start.simulated


def test_simulated_start_keeps_a_documented_example_before_extra_code():
    s = _terminal_script(
        Shot("terminal", "start", command="npm start", step_kind="run", simulated=True, seconds=12),
    )
    s.chapters.insert(1, Chapter("architecture", "Code", "g", 2, "brief.json", [
        Shot("diagram", "imports", seconds=8),
        Shot("code", "helper", path="clock.js", seconds=10),
    ]))
    example = "Run `npm start` to convert 62500 milliseconds to 00:01:02,500."
    s.chapters.append(Chapter("outro", "Try it", "g", 3, "brief.json", [
        Shot("title", "`npm start`", seconds=3),
        Shot("title", example, seconds=6),
    ]))
    fit_to_length(s, 31)
    assert [shot.what for ch in s.chapters for shot in ch.shots] == [
        "X", "imports", "start", example,
    ]
    assert s.chapters[2].shots[0].simulated
