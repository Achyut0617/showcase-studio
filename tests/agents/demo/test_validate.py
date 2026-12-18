import copy

from showcase.agents.demo.planner import plan_demo
from showcase.agents.demo.validate import problems

from .conftest import BRIEF

GOOD = {"version": 1, "simulated": False, "chapters": [
    {"id": "intro", "shots": [{"kind": "title", "what": "X", "seconds": 3}]},
    {"id": "run", "shots": [{"kind": "terminal", "what": "start", "command": "npm start",
                             "simulated": False, "seconds": 8}]},
]}


def test_a_good_script_has_no_problems():
    assert problems(GOOD) == []


def test_what_the_planner_writes_is_valid(make_analysis):
    script = plan_demo(make_analysis(brief=BRIEF, files=("app/main.py", "app/api.py")))
    assert problems(script.to_dict()) == []


def test_every_mistake_is_listed():
    bad = copy.deepcopy(GOOD)
    bad["version"] = 9
    bad["chapters"][0]["shots"][0] = {"kind": "browser", "what": "", "seconds": -1}
    bad["chapters"][1]["id"] = "intro"
    bad["chapters"][1]["shots"][0].pop("command")
    found = problems(bad)
    assert "version must be 1, got 9" in found
    assert any("kind must be one of" in p for p in found)
    assert any("what must say" in p for p in found)
    assert any("seconds must be" in p for p in found)
    assert any("used twice" in p for p in found)
    assert any("needs its command" in p for p in found)


def test_a_simulated_run_cannot_have_real_clips():
    bad = copy.deepcopy(GOOD)
    bad["simulated"] = True
    assert problems(bad) == [
        "chapter 'run': the run was simulated, so its terminal shots must be too"]


def test_not_an_object_or_no_chapters():
    assert problems([]) == ["the demo script must be a JSON object"]
    assert "chapters must be a non-empty list" in problems({"version": 1, "simulated": False})
