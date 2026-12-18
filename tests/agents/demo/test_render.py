from showcase.agents.demo.render import render_plan

DATA = {"project": "NearbyConnect", "simulated": True,
        "simulated_reason": "not run: docker is not installed", "total_seconds": 21,
        "chapters": [
            {"id": "intro", "title": "What NearbyConnect is", "goal": "say what it does",
             "source": "brief.json", "seconds": 4,
             "shots": [{"kind": "title", "what": "NearbyConnect", "seconds": 4}]},
            {"id": "run", "title": "See it run", "goal": "show it working",
             "source": "run_report.json", "seconds": 17,
             "shots": [{"kind": "terminal", "what": "start the project", "command": "npm start",
                        "simulated": True, "seconds": 12},
                       {"kind": "code", "what": "main", "path": "app/main.py", "seconds": 5}]},
        ],
        "dropped": [{"chapter": "notable", "what": "Built in a weekend", "why": "over 20s"}]}


def test_plan_page_has_chapters_shots_and_cuts():
    page = render_plan(DATA)
    assert page.startswith("# Demo plan: NearbyConnect\n")
    assert "About 21s in 2 chapters." in page
    assert "**Simulated run.**" in page and "docker is not installed" in page
    assert "## 2. See it run (17s)" in page
    assert "- **Terminal**, 12s: start the project (`npm start`) _simulated_" in page
    assert "- **Code**, 5s: main (`app/main.py`)" in page
    assert "- notable: Built in a weekend (over 20s)" in page


def test_a_real_run_has_no_simulated_banner():
    page = render_plan({**DATA, "simulated": False, "dropped": []})
    assert "Simulated run" not in page and "Cut to fit" not in page
