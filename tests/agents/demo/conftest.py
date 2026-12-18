from pathlib import Path

import pytest

from showcase.agents.docs.writer import Analysis

BRIEF = {
    "name": "NearbyConnect",
    "one_liner": "Find people near you who share a hobby.",
    "problem": "Students can't find study partners on campus.",
    "how_to_run": ["docker compose up", "open http://localhost:8000"],
    "architecture": [
        {"component": "API", "files": ["app/api.py"], "role": "serves the REST endpoints"},
        {"component": "Matcher", "files": ["app/match.py"], "role": "pairs nearby users"},
    ],
    "entry_points": [{"path": "app/main.py", "what": "starts the web server"}],
    "notable": ["Geohash buckets in app/match.py keep lookups fast", "Built in a weekend"],
}


@pytest.fixture
def make_analysis(tmp_path):
    def make(brief=None, run_report=None, code_map=None, files=("app/main.py",)) -> Analysis:
        repo = tmp_path / "repo"
        for rel in files:
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text("x = 1\n", encoding="utf-8")
        ingest = {"source": "https://github.com/me/NearbyConnect", "repo_dir": "input/repo",
                  "files": [{"path": f} for f in files]}
        return Analysis(ingest=ingest, code_map=code_map or {}, brief=brief,
                        repo=Path(repo), run_report=run_report)

    return make
