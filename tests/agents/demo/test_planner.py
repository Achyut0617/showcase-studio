from showcase.agents.demo.planner import intro_chapter, outro_chapter, plan_demo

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
