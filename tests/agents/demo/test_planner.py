from showcase.agents.demo.planner import (
    architecture_chapter,
    entry_chapter,
    intro_chapter,
    outro_chapter,
    plan_demo,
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


def test_plan_orders_chapters(make_analysis):
    script = plan_demo(make_analysis(brief=BRIEF, files=("app/main.py", "app/api.py")))
    assert [c.id for c in script.chapters] == ["intro", "architecture", "entry", "outro"]
