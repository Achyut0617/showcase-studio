import json

from showcase.agents.docs.writer import Analysis
from showcase.agents.runner.plan import plan_run


def analysis(tmp_path, files: dict[str, str]) -> Analysis:
    repo = tmp_path / "repo"
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8")
    ingest = {"source": str(repo), "manifests": sorted(files), "files": [], "languages": {}}
    return Analysis(ingest=ingest, code_map={}, brief=None, repo=repo)


def test_node_project_installs_then_runs_then_tests(tmp_path):
    pkg = {"scripts": {"start": "node index.js", "test": "jest", "build": "tsc"}}
    plan = plan_run(analysis(tmp_path, {"package.json": json.dumps(pkg)}))
    assert [(s.kind, s.command) for s in plan.steps] == [
        ("install", "npm install"),
        ("run", "npm start"),
        ("test", "npm run test"),
    ]
    assert all(s.source == "package.json" for s in plan.steps)


def test_docker_commands_are_skipped_with_a_reason(tmp_path):
    plan = plan_run(analysis(tmp_path, {"Dockerfile": "FROM python:3.12\n",
                                        "requirements.txt": "flask\n"}))
    assert [s.command for s in plan.steps] == ["pip install -r requirements.txt"]
    assert {s["command"] for s in plan.skipped} == {"docker build -t app .",
                                                    "docker run --rm app"}
    assert all("Docker" in s["why"] for s in plan.skipped)


def test_board_upload_is_never_planned(tmp_path):
    plan = plan_run(analysis(tmp_path, {"platformio.ini": "[env:esp32]\n"}))
    assert [s.command for s in plan.steps] == ["pio run"]
    assert plan.skipped[0]["command"] == "pio run --target upload"


def test_at_most_one_run_step(tmp_path):
    pkg = {"scripts": {"dev": "vite", "start": "node ."}}
    plan = plan_run(analysis(tmp_path, {"package.json": json.dumps(pkg),
                                        "go.mod": "module x\n"}))
    assert [s.command for s in plan.steps if s.kind == "run"] == ["go run ."]


def test_nothing_to_run_gives_an_empty_plan(tmp_path):
    plan = plan_run(analysis(tmp_path, {}))
    assert plan.empty
    assert plan.to_dict() == {"steps": [], "skipped": []}


def test_flutter_run_is_skipped_but_pub_get_is_planned(tmp_path):
    plan = plan_run(analysis(tmp_path, {"pubspec.yaml": "name: app\n"}))
    assert [s.command for s in plan.steps] == ["flutter pub get"]
    assert plan.skipped[0]["command"] == "flutter run"
    assert "emulator" in plan.skipped[0]["why"]
