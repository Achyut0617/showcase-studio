import json

import pytest

from showcase.agents.docs.writer import DocsError, load_analysis


def write_analysis(job, ingest=None, code_map=None, brief=None):
    ingest = ingest or {"source": "https://github.com/Achyut0617/NearbyConnect.git",
                        "repo_dir": "input/repo", "files": [], "languages": {},
                        "manifests": [], "sensitive_files": [], "primary_language": None,
                        "totals": {"files": 0, "bytes": 0, "code_lines": 0}}
    code_map = code_map or {"summary": {"modules": 0, "symbols": 0, "dependency_edges": 0,
                                        "entry_points": [], "hubs": []},
                            "modules": {}, "dependencies": [], "calls": [],
                            "external_packages": {}, "parse_errors": {}}
    (job / "ingest.json").write_text(json.dumps(ingest))
    (job / "code_map.json").write_text(json.dumps(code_map))
    if brief is not None:
        (job / "brief.json").write_text(json.dumps(brief))
    return job


def test_load_analysis_reads_files_and_names_project(tmp_path):
    a = load_analysis(write_analysis(tmp_path))
    assert a.brief is None
    assert a.name == "NearbyConnect"
    assert a.repo == tmp_path / "input" / "repo"


def test_brief_name_wins(tmp_path):
    a = load_analysis(write_analysis(tmp_path, brief={"name": "Nearby Connect"}))
    assert a.name == "Nearby Connect"


def test_missing_ingest_names_the_file(tmp_path):
    with pytest.raises(DocsError, match="ingest.json"):
        load_analysis(tmp_path)


def test_corrupt_code_map_names_the_file(tmp_path):
    write_analysis(tmp_path)
    (tmp_path / "code_map.json").write_text("{nope")
    with pytest.raises(DocsError, match="code_map.json"):
        load_analysis(tmp_path)


def test_render_tree_folders_first_and_nested():
    from showcase.agents.docs.writer import render_tree

    out = render_tree(["README.md", "app/main.py", "app/db/models.py"])
    assert out.splitlines() == [
        "├── app/",
        "│   ├── db/",
        "│   │   └── models.py",
        "│   └── main.py",
        "└── README.md",
    ]


def test_render_tree_cuts_depth_and_size():
    from showcase.agents.docs.writer import render_tree

    deep = render_tree(["a/b/c/d/e.py"], max_depth=2)
    assert "e.py" not in deep and "b/" in deep
    big = render_tree([f"f{i:03}.py" for i in range(100)], max_entries=10)
    assert big.splitlines()[-1] == "... 90 more"


def test_dependency_diagram_draws_edges_with_safe_ids():
    from showcase.agents.docs.writer import dependency_diagram

    cm = {"dependencies": [{"from": "app/main.py", "to": "app/db.py"}]}
    out = dependency_diagram(cm)
    assert out.startswith("```mermaid\ngraph LR")
    assert 'm_app_main_py["app/main.py"]' in out
    assert "m_app_main_py --> m_app_db_py" in out


def test_dependency_diagram_none_without_imports_and_caps_nodes():
    from showcase.agents.docs.writer import dependency_diagram

    assert dependency_diagram({"dependencies": []}) is None
    deps = [{"from": "hub.py", "to": f"m{i}.py"} for i in range(30)]
    out = dependency_diagram({"dependencies": deps}, max_nodes=5)
    assert out.count('"]') == 5
    assert "26 less-connected modules" in out


def _analysis_with(tmp_path, files: dict[str, str]):
    repo = tmp_path / "input" / "repo"
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    write_analysis(tmp_path, ingest={"source": "x", "repo_dir": "input/repo",
                                     "manifests": sorted(files), "files": []})
    return load_analysis(tmp_path)


def test_setup_steps_from_package_json_and_requirements(tmp_path):
    from showcase.agents.docs.writer import setup_steps

    a = _analysis_with(tmp_path, {
        "requirements.txt": "flask\n",
        "web/package.json": json.dumps({"scripts": {"dev": "vite", "test": "vitest"}}),
    })
    cmds = [(s.command, s.source, s.kind) for s in setup_steps(a)]
    assert cmds == [
        ("pip install -r requirements.txt", "requirements.txt", "install"),
        ("(cd web && npm install)", "web/package.json", "install"),
        ("(cd web && npm run dev)", "web/package.json", "run"),
        ("(cd web && npm run test)", "web/package.json", "test"),
    ]


def test_setup_steps_pyproject_scripts_and_bad_files(tmp_path):
    from showcase.agents.docs.writer import setup_steps

    a = _analysis_with(tmp_path, {
        "pyproject.toml": '[project]\nname="x"\n[project.scripts]\ntool = "x.cli:main"\n',
        "package.json": "{broken",
    })
    cmds = [s.command for s in setup_steps(a)]
    assert cmds == ["npm install", "pip install -e .", "tool --help"]


def test_env_var_names_reads_names_not_values(tmp_path):
    from showcase.agents.docs.writer import env_var_names

    repo = tmp_path / "input" / "repo"
    repo.mkdir(parents=True)
    (repo / ".env.example").write_text("# comment\nAPI_KEY=sk-real-looking\nexport DB_URL=x\n"
                                       "API_KEY=again\n")
    (repo / ".env").write_text("SECRET=1\n")
    files = [{"path": ".env.example", "sensitive": False, "skipped": None},
             {"path": ".env", "sensitive": True, "skipped": None}]
    write_analysis(tmp_path, ingest={"source": "x", "repo_dir": "input/repo", "files": files})
    found = env_var_names(load_analysis(tmp_path))
    assert found == {".env.example": ["API_KEY", "DB_URL"]}
    assert "sk-real" not in json.dumps(found)


def test_render_setup_sections_and_todos(tmp_path):
    from showcase.agents.docs.writer import render_setup

    a = _analysis_with(tmp_path, {"package.json": json.dumps({"scripts": {"start": "node ."}})})
    a.ingest["languages"] = {"JavaScript": {"kind": "code", "files": 1, "lines": 3},
                             "Markdown": {"kind": "docs", "files": 1, "lines": 1}}
    md = render_setup(a)
    assert md.startswith("# Setting up ")
    assert "- JavaScript" in md and "Markdown" not in md
    assert "npm install" in md and "npm start" in md
    assert "_From: `package.json`._" in md
    assert "## Test" not in md


def test_render_setup_without_manifests_leaves_todos(tmp_path):
    from showcase.agents.docs.writer import render_setup

    md = render_setup(_analysis_with(tmp_path, {}))
    assert md.count("TODO (author)") == 3


def test_render_architecture_from_code_map(tmp_path):
    from showcase.agents.docs.writer import render_architecture

    write_analysis(tmp_path, ingest={
        "source": "x/NearbyConnect", "repo_dir": "input/repo", "primary_language": "Python",
        "totals": {"files": 3, "code_lines": 40},
        "files": [{"path": "app/main.py"}, {"path": "app/db.py"},
                  {"path": ".env", "sensitive": True}],
    }, code_map={
        "summary": {"modules": 2, "symbols": 4,
                    "entry_points": [{"path": "app/main.py", "why": "conventional name"}],
                    "hubs": [{"path": "app/db.py", "used_by": 1}]},
        "modules": {"app/db.py": {"doc": "Database access.\nMore."}},
        "dependencies": [{"from": "app/main.py", "to": "app/db.py"}],
        "external_packages": {"flask": 2},
    })
    md = render_architecture(load_analysis(tmp_path))
    assert "3 files, 40 lines of code; primary language Python" in md
    assert "└── main.py" in md and ".env" not in md
    assert "- `app/main.py` - found by conventional name" in md
    assert "```mermaid" in md
    assert "- `app/db.py` - imported by 1: Database access." in md
    assert "`flask`" in md
    assert "TODO (author)" in md  # no brief yet


def test_render_architecture_uses_brief_components(tmp_path):
    from showcase.agents.docs.writer import render_architecture

    write_analysis(tmp_path, brief={"architecture": [
        {"component": "API", "files": ["app/main.py"], "role": "serves requests"}]})
    md = render_architecture(load_analysis(tmp_path))
    assert "- **API** - serves requests (`app/main.py`)" in md
    assert "TODO" not in md


def test_render_readme_without_brief_uses_facts(tmp_path):
    from showcase.agents.docs.writer import render_readme

    a = _analysis_with(tmp_path, {"requirements.txt": "flask\n"})
    a.ingest["languages"] = {"Python": {"kind": "code", "lines": 120}}
    a.code_map["external_packages"] = {"flask": 3}
    md = render_readme(a)
    assert "TODO (author)" in md
    assert "- Python (120 lines)" in md and "`flask`" in md
    assert "pip install -r requirements.txt" in md
    assert "[SETUP.md](SETUP.md)" in md


def test_render_readme_with_brief(tmp_path):
    from showcase.agents.docs.writer import render_readme

    write_analysis(tmp_path, brief={"name": "NearbyConnect", "one_liner": "Finds people nearby.",
                                    "problem": "Hard to meet.", "how_it_works": ["a", "b"],
                                    "tech_stack": ["FastAPI"]})
    md = render_readme(load_analysis(tmp_path))
    assert md.startswith("# NearbyConnect\n\nFinds people nearby.")
    assert "1. a\n2. b" in md and "- FastAPI" in md and "TODO" not in md


def test_footer_names_commit_and_brief_state(tmp_path):
    from showcase.agents.docs.writer import provenance_footer, render_all

    write_analysis(tmp_path, ingest={"source": "https://github.com/a/b", "repo_dir": "input/repo",
                                     "fetched": {"kind": "git", "commit": "0123456789abcdef"}})
    a = load_analysis(tmp_path)
    foot = provenance_footer(a)
    assert "commit `0123456789ab`" in foot and "code analysis only" in foot
    pages = render_all(a)
    assert set(pages) == {"README.md", "SETUP.md", "ARCHITECTURE.md", "TUTORIAL.md"}
    assert all(p.endswith("Review before publishing._\n") for p in pages.values())


def test_write_docs_stage_writes_pages_index_and_log(tmp_path, sample_source):
    from datetime import datetime

    from showcase.agents.analyzer.stage import AnalyzeStage
    from showcase.agents.docs.writer import WriteDocsStage
    from showcase.core.job import Job

    job = Job.create(sample_source, tmp_path / "jobs", now=datetime(2026, 11, 30, 9, 0, 0))
    AnalyzeStage().run(job)
    WriteDocsStage().run(job)
    for name in ("README.md", "SETUP.md", "ARCHITECTURE.md", "TUTORIAL.md"):
        assert (job.path / "docs" / name).read_text().strip()
    index = json.loads((job.path / "docs" / "index.json").read_text())
    assert index["used_brief"] is False
    assert index["pages"]["README.md"]["todos"] >= 1
    assert "TODOs left for the author" in (job.path / "logs" / "write_docs.log").read_text()
    assert "app/main.py" in (job.path / "docs" / "ARCHITECTURE.md").read_text()


def test_write_docs_stage_fails_clearly_without_analysis(tmp_path, sample_source):
    from showcase.agents.docs.writer import WriteDocsStage
    from showcase.core.job import Job

    job = Job.create(sample_source, tmp_path / "jobs")
    with pytest.raises(DocsError, match="run the analyze stage first"):
        WriteDocsStage().run(job)


def test_nested_dockerfile_is_not_a_setup_step(tmp_path):
    from showcase.agents.docs.writer import setup_steps

    a = _analysis_with(tmp_path, {"Dockerfile": "FROM x\n", "sandbox/Dockerfile": "FROM y\n"})
    cmds = [s.command for s in setup_steps(a)]
    assert cmds == ["docker build -t app .", "docker run --rm app"]


def test_setup_reports_the_sandbox_check_when_the_project_was_run(tmp_path):
    from showcase.agents.docs.writer import render_setup

    write_analysis(tmp_path)
    assert "sandbox" not in render_setup(load_analysis(tmp_path))
    (tmp_path / "run_report.json").write_text(json.dumps({
        "simulated": False, "reason": "the project started in the sandbox",
        "steps": [{"command": "npm install", "status": "ok"},
                  {"command": "npm start", "status": "still_running"}]}))
    page = render_setup(load_analysis(tmp_path))
    assert "## Checked in a sandbox" in page
    assert "- `npm install` - worked" in page
    assert "- `npm start` - started" in page


def test_setup_warns_when_the_run_was_simulated(tmp_path):
    from showcase.agents.docs.writer import render_setup

    write_analysis(tmp_path)
    (tmp_path / "run_report.json").write_text(json.dumps(
        {"simulated": True, "reason": "not run: docker is not installed", "steps": []}))
    page = render_setup(load_analysis(tmp_path))
    assert "**Not verified:** not run: docker is not installed" in page


def test_setup_steps_use_the_package_manager_of_the_lock_file(tmp_path):
    from showcase.agents.docs.writer import setup_steps

    pkg = json.dumps({"scripts": {"dev": "vite", "test": "vitest"}})
    a = _analysis_with(tmp_path, {
        "package.json": pkg, "pnpm-lock.yaml": "lockfileVersion: 9\n",
        "web/package.json": pkg, "web/yarn.lock": "# yarn\n",
    })
    cmds = [s.command for s in setup_steps(a)]
    assert cmds == [
        "pnpm install", "pnpm run dev", "pnpm run test",
        "(cd web && yarn install)", "(cd web && yarn run dev)", "(cd web && yarn run test)",
    ]


def test_setup_steps_use_npm_ci_when_package_lock_is_there(tmp_path):
    from showcase.agents.docs.writer import setup_steps

    a = _analysis_with(tmp_path, {
        "package.json": json.dumps({"scripts": {"start": "node ."}}),
        "package-lock.json": "{}",
        "old/package.json": "{}",
    })
    assert [s.command for s in setup_steps(a)] == [
        "npm ci", "npm start", "(cd old && npm install)",
    ]


def test_setup_steps_read_poetry_scripts(tmp_path):
    from showcase.agents.docs.writer import setup_steps

    a = _analysis_with(tmp_path, {
        "pyproject.toml": '[tool.poetry]\nname="x"\n[tool.poetry.scripts]\n'
                          'serve = "x.app:run"\n',
    })
    assert [s.command for s in setup_steps(a)] == ["pip install -e .", "serve --help"]


@pytest.mark.parametrize("manifest, expected", [
    ("Package.swift", ["swift build", "swift run"]),
    ("build.zig", ["zig build", "zig build run"]),
    ("mix.exs", ["mix deps.get", "mix run"]),
    ("Project.toml", ["julia --project=. -e 'using Pkg; Pkg.instantiate()'"]),
])
def test_setup_steps_for_swift_zig_elixir_and_julia(tmp_path, manifest, expected):
    from showcase.agents.docs.writer import setup_steps

    a = _analysis_with(tmp_path, {manifest: "\n"})
    assert [s.command for s in setup_steps(a)] == expected


def test_compose_yml_is_a_setup_step_like_compose_yaml(tmp_path):
    from showcase.agents.docs.writer import setup_steps

    a = _analysis_with(tmp_path, {"compose.yml": "services: {}\n"})
    assert [(s.command, s.kind) for s in setup_steps(a)] == [("docker compose up", "run")]


def test_gradle_uses_the_wrapper_only_when_the_project_has_one(tmp_path):
    from showcase.agents.docs.writer import setup_steps

    without = _analysis_with(tmp_path / "a", {"build.gradle": "\n"})
    assert [s.command for s in setup_steps(without)] == ["gradle build"]
    with_wrapper = _analysis_with(tmp_path / "b", {"build.gradle.kts": "\n",
                                                   "gradlew": "#!/bin/sh\n"})
    assert [s.command for s in setup_steps(with_wrapper)] == ["./gradlew build"]


def test_nested_gradle_project_looks_for_the_wrapper_in_its_own_folder(tmp_path):
    from showcase.agents.docs.writer import setup_steps

    a = _analysis_with(tmp_path, {"app/build.gradle": "\n", "app/gradlew": "#!/bin/sh\n"})
    assert [s.command for s in setup_steps(a)] == ["(cd app && ./gradlew build)"]


def test_maven_uses_mvnw_when_the_project_ships_it(tmp_path):
    from showcase.agents.docs.writer import setup_steps

    plain = _analysis_with(tmp_path / "a", {"pom.xml": "<project/>\n"})
    assert [s.command for s in setup_steps(plain)] == ["mvn package"]
    wrapped = _analysis_with(tmp_path / "b", {"pom.xml": "<project/>\n", "mvnw": "#!/bin/sh\n"})
    assert [s.command for s in setup_steps(wrapped)] == ["./mvnw package"]


def test_uv_lock_installs_what_it_pinned(tmp_path):
    from showcase.agents.docs.writer import setup_steps

    a = _analysis_with(tmp_path, {
        "pyproject.toml": '[project]\nname="x"\n[project.scripts]\nserve = "x.app:run"\n',
        "uv.lock": "version = 1\n",
    })
    assert [s.command for s in setup_steps(a)] == ["uv sync --frozen", "uv run serve --help"]


def test_uv_lock_in_a_subfolder(tmp_path):
    from showcase.agents.docs.writer import setup_steps

    a = _analysis_with(tmp_path, {
        "api/pyproject.toml": '[project]\nname="api"\n',
        "api/uv.lock": "version = 1\n",
    })
    assert [s.command for s in setup_steps(a)] == ["(cd api && uv sync --frozen)"]


def test_uv_lock_next_to_another_pyproject_does_not_count(tmp_path):
    from showcase.agents.docs.writer import setup_steps

    a = _analysis_with(tmp_path, {
        "pyproject.toml": '[project]\nname="x"\n',
        "tools/uv.lock": "version = 1\n",
    })
    assert [s.command for s in setup_steps(a)] == ["pip install -e ."]


def test_poetry_lock_installs_with_poetry(tmp_path):
    from showcase.agents.docs.writer import setup_steps

    a = _analysis_with(tmp_path, {
        "pyproject.toml": '[tool.poetry]\nname="x"\n[tool.poetry.scripts]\n'
                          'serve = "x.app:run"\n',
        "poetry.lock": "# lock\n",
    })
    assert [s.command for s in setup_steps(a)] == ["poetry install", "poetry run serve --help"]


def test_uv_lock_wins_over_poetry_lock(tmp_path):
    from showcase.agents.docs.writer import setup_steps

    a = _analysis_with(tmp_path, {
        "pyproject.toml": '[project]\nname="x"\n',
        "uv.lock": "version = 1\n",
        "poetry.lock": "# old\n",
    })
    assert [s.command for s in setup_steps(a)] == ["uv sync --frozen"]
