from showcase.agents.demo.planner import (
    architecture_chapter,
    entry_chapter,
    intro_chapter,
    notable_chapter,
    outro_chapter,
    plan_demo,
    run_chapter,
)

from .conftest import BRIEF


def test_intro_uses_the_brief(make_analysis):
    ch = intro_chapter(make_analysis(brief=BRIEF))
    assert [s.what for s in ch.shots] == [
        "NearbyConnect", BRIEF["one_liner"], BRIEF["problem"]]
    assert ch.source == "brief.json" and ch.priority == 1


def test_intro_without_a_brief_is_only_the_name(make_analysis):
    ch = intro_chapter(make_analysis())
    assert [s.what for s in ch.shots] == ["NearbyConnect"]
    assert ch.source == "ingest.json"


def test_outro_lists_run_steps_then_source(make_analysis):
    ch = outro_chapter(make_analysis(brief=BRIEF))
    assert [s.what for s in ch.shots] == [
        "docker compose up", "open http://localhost:8000",
        "Source: https://github.com/me/NearbyConnect"]


def test_blank_brief_fields_are_left_out(make_analysis):
    ch = intro_chapter(make_analysis(brief={"name": "X", "one_liner": "  ", "problem": 3}))
    assert [s.what for s in ch.shots] == ["X"]


def test_no_run_report_means_simulated(make_analysis):
    script = plan_demo(make_analysis(brief=BRIEF))
    assert script.simulated is True
    assert "not tried" in script.simulated_reason


def test_a_real_run_is_not_simulated(make_analysis):
    script = plan_demo(make_analysis(brief=BRIEF, run_report={"simulated": False,
                                                              "reason": "it started"}))
    assert script.simulated is False and script.simulated_reason is None


def test_architecture_shows_parts_that_exist(make_analysis):
    a = make_analysis(brief=BRIEF, files=("app/api.py",),
                      code_map={"dependencies": [{"from": "a", "to": "b"}]})
    ch = architecture_chapter(a)
    assert [s.kind for s in ch.shots] == ["diagram", "code"]
    assert ch.shots[1].path == "app/api.py"
    assert ch.shots[1].what == "API: serves the REST endpoints"


def test_architecture_falls_back_to_hubs(make_analysis):
    a = make_analysis(files=("core/db.py",),
                      code_map={"summary": {"hubs": [{"path": "core/db.py"},
                                                     {"path": "gone.py"}]}})
    ch = architecture_chapter(a)
    assert ch.source == "code_map.json" and [s.path for s in ch.shots] == ["core/db.py"]


def test_no_architecture_facts_means_no_chapter(make_analysis):
    assert architecture_chapter(make_analysis(brief={"architecture": []})) is None


def test_architecture_is_capped(make_analysis):
    parts = [{"component": f"P{i}", "files": [f"p{i}.py"]} for i in range(6)]
    a = make_analysis(brief={"architecture": parts}, files=[f"p{i}.py" for i in range(6)])
    assert len(architecture_chapter(a, max_parts=4).shots) == 4


def test_entry_points_from_the_brief(make_analysis):
    ch = entry_chapter(make_analysis(brief=BRIEF))
    assert [(s.path, s.what) for s in ch.shots] == [("app/main.py", "starts the web server")]


def test_entry_points_from_the_code_map_skip_missing_and_repeats(make_analysis):
    cm = {"summary": {"entry_points": [{"path": "app/main.py", "why": "has __main__"},
                                       {"path": "app/main.py", "why": "again"},
                                       {"path": "nope.py", "why": "gone"}]}}
    ch = entry_chapter(make_analysis(code_map=cm))
    assert ch.source == "code_map.json"
    assert [(s.path, s.what) for s in ch.shots] == [("app/main.py", "has __main__")]


def test_no_entry_points_means_no_chapter(make_analysis):
    assert entry_chapter(make_analysis()) is None


def test_plan_orders_chapters(make_analysis):  # no run report yet, so no run chapter
    script = plan_demo(make_analysis(brief=BRIEF, files=("app/main.py", "app/api.py")))
    assert [c.id for c in script.chapters] == ["intro", "architecture", "entry", "notable", "outro"]


REAL_RUN = {"simulated": False, "reason": "the project started in the sandbox", "steps": [
    {"command": "npm ci", "kind": "install", "status": "ok"},
    {"command": "npm start", "kind": "run", "status": "still_running"},
    {"command": "npm test", "kind": "test", "status": "failed"},
], "plan": {"steps": []}}


def test_run_chapter_from_a_real_run(make_analysis):
    ch = run_chapter(make_analysis(run_report=REAL_RUN))
    assert [(s.command, s.simulated) for s in ch.shots] == [
        ("npm ci", False), ("npm start", False), ("npm test", True)]
    assert [s["step_kind"] for s in ch.to_dict()["shots"]] == ["install", "run", "test"]
    assert ch.shots[1].what == "start the project" and ch.source == "run_report.json"


def test_skipped_steps_are_not_filmed(make_analysis):
    report = {**REAL_RUN, "steps": REAL_RUN["steps"][:1] + [
        {"command": "npm start", "kind": "run", "status": "skipped", "why": "install failed"}]}
    assert [s.command for s in run_chapter(make_analysis(run_report=report)).shots] == ["npm ci"]


def test_nothing_ran_shows_the_plan_as_simulated(make_analysis):
    report = {"simulated": True, "reason": "not run: docker is not installed", "steps": [],
              "plan": {"steps": [{"command": "go run .", "kind": "run", "source": "go.mod"}]}}
    ch = run_chapter(make_analysis(run_report=report))
    assert [(s.command, s.status, s.simulated) for s in ch.shots] == [
        ("go run .", "not_run", True)]
    assert ch.shots[0].step_kind == "run"


def test_no_report_or_nothing_planned_means_no_run_chapter(make_analysis):
    assert run_chapter(make_analysis()) is None
    empty = {"simulated": True, "steps": [], "plan": {"steps": []}}
    assert run_chapter(make_analysis(run_report=empty)) is None


def test_plan_puts_the_run_right_after_the_intro(make_analysis):
    script = plan_demo(make_analysis(brief=BRIEF, run_report=REAL_RUN))
    assert [c.id for c in script.chapters][:2] == ["intro", "run"]


def test_notable_points_pin_to_files_they_name(make_analysis):
    ch = notable_chapter(make_analysis(brief=BRIEF, files=("app/match.py",)))
    assert [(s.kind, s.path) for s in ch.shots] == [("code", "app/match.py"), ("title", None)]


def test_a_named_file_that_is_not_in_the_repo_stays_a_title(make_analysis):
    ch = notable_chapter(make_analysis(brief={"notable": ["see lib/fast.c"]}))
    assert ch.shots[0].kind == "title"


def test_no_notable_points_means_no_chapter(make_analysis):
    assert notable_chapter(make_analysis(brief={"notable": ["", None]})) is None
