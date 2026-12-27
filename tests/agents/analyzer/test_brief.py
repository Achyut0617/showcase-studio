import json
from unittest.mock import patch

import pytest

from showcase.agents.analyzer.brief import (
    BriefError,
    build_brief_prompt,
    generate_brief,
    parse_brief_reply,
    render_brief_md,
)
from showcase.agents.analyzer.codemap import build_code_map
from showcase.agents.analyzer.ingest import scan_tree
from showcase.core.llm import FakeLLM, UsageLog


def make_repo(root, extra=None):
    files = {
        "README.md": "# Chatty\nA tiny chat server.\n",
        "requirements.txt": "flask\n",
        "app/__init__.py": "",
        "app/main.py": 'from .db import connect\nif __name__ == "__main__":\n    connect()\n',
        "app/db.py": '"""Database helpers."""\ndef connect():\n    """Open the DB."""\n',
        ".env": "SECRET_TOKEN=hunter2\n",
        **(extra or {}),
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    scan = scan_tree(root)
    ingest = {"source": str(root), **scan}
    return ingest, build_code_map(root, scan)


def test_prompt_contains_material_but_never_secrets(tmp_path):
    ingest, cm = make_repo(tmp_path)
    system, user = build_brief_prompt(tmp_path, ingest, cm)
    assert system.role == "system" and "JSON" in system.content
    text = user.content
    assert "A tiny chat server." in text
    assert "flask" in text
    assert "app/db.py — Database helpers." in text
    assert "connect (Open the DB.)" in text
    assert "entry point app/main.py" in text
    assert ".env" in text  # named, so the brief knows config exists
    assert "hunter2" not in text  # but never quoted


def test_prompt_respects_budget_and_says_what_was_cut(tmp_path):
    extra = {f"pkg/m{i:03}.py": f'"""Module {i} {"x" * 200}."""\n' for i in range(300)}
    ingest, cm = make_repo(tmp_path, extra)
    _, user = build_brief_prompt(tmp_path, ingest, cm, budget_chars=8_000)
    assert len(user.content) <= 8_000
    assert "more modules not shown" in user.content
    # the entry point is listed before ordinary modules, so it survives trimming
    assert "- app/main.py" in user.content


def test_omission_notice_fits_even_when_the_last_module_just_fits(tmp_path):
    doc = '"""' + "x" * 100 + '"""'
    ingest, cm = make_repo(tmp_path, {f"pkg/m{i}.py": doc for i in range(15)})
    _, full = build_brief_prompt(tmp_path, ingest, cm)
    # Leave one character after the penultimate module, less than the notice needs.
    budget = len(full.content) - len("- pkg/m9.py — " + "x" * 100)
    _, limited = build_brief_prompt(tmp_path, ingest, cm, budget_chars=budget)
    assert len(limited.content) <= budget
    assert "more modules not shown" in limited.content
    assert "- app/main.py" in limited.content


def test_huge_readme_cannot_crowd_out_modules(tmp_path):
    ingest, cm = make_repo(tmp_path, {"setup.cfg": "y" * 3_000, "Makefile": "z" * 3_000})
    (tmp_path / "README.md").write_text("w" * 50_000)
    _, user = build_brief_prompt(tmp_path, ingest, cm, budget_chars=6_000)
    assert len(user.content) <= 6_000
    assert "- app/main.py" in user.content


def good_reply(**over):
    data = {
        "name": "Chatty",
        "one_liner": "A tiny chat server.",
        "problem": "Talk to people nearby.",
        "audience": "Students",
        "how_it_works": ["app/main.py calls connect() in app/db.py"],
        "architecture": [
            {"component": "Storage", "files": ["app/db.py", "app/ghost.py"], "role": "DB"}
        ],
        "tech_stack": ["Python", "Flask"],
        "entry_points": [
            {"path": "app/main.py", "what": "python -m app.main"},
            {"path": "server.py", "what": "invented"},
        ],
        "how_to_run": ["pip install -r requirements.txt"],
        "notable": ["Relative imports"],
        "open_questions": ["Which database?"],
    }
    data.update(over)
    return data


KNOWN = {"app/main.py", "app/db.py", "README.md"}


def test_parse_drops_made_up_paths():
    brief = parse_brief_reply("```json\n" + json.dumps(good_reply()) + "\n```", KNOWN)
    assert brief["architecture"][0]["files"] == ["app/db.py"]
    assert [e["path"] for e in brief["entry_points"]] == ["app/main.py"]
    assert brief["unverified_paths"] == ["app/ghost.py", "server.py"]


@pytest.mark.parametrize("item,field", [
    ({"files": "app/db.py"}, "files"),
    ({"files": None}, "files"),
    ({"files": ["app/db.py", {"path": "app/main.py"}]}, "files"),
    ({"component": ["Storage"]}, "component"),
    ({"role": 1}, "role"),
])
def test_invalid_architecture_identifies_the_nested_field(item, field):
    reply = good_reply(architecture=[{"files": []}, item])
    with pytest.raises(BriefError) as err:
        parse_brief_reply(json.dumps(reply), KNOWN)
    assert f"architecture[1].{field}" in str(err.value)


@pytest.mark.parametrize("entry", [{"path": "  "}, {"path": "app/main.py", "what": []}])
def test_invalid_entry_point_fields_trigger_a_retry(entry):
    with pytest.raises(BriefError, match="entry_points"):
        parse_brief_reply(json.dumps(good_reply(entry_points=[entry])), KNOWN)


def test_optional_details_can_be_omitted_when_unknown():
    reply = good_reply(architecture=[{"component": "Storage"}],
                       entry_points=[{"path": "app/main.py"}])
    parsed = parse_brief_reply(json.dumps(reply), KNOWN)
    assert parsed["architecture"][0]["files"] == []
    assert parsed["entry_points"] == reply["entry_points"]


def test_parse_accepts_prose_around_json():
    brief = parse_brief_reply("Here you go:\n" + json.dumps(good_reply()) + "\nThanks", KNOWN)
    assert brief["name"] == "Chatty"


@pytest.mark.parametrize("reply,msg", [
    ("no json here", "no JSON object"),
    ("{broken", "no JSON object"),
    ('{"a": }', "not valid JSON"),
    (json.dumps([good_reply()]), "not an object"),
    ("```json\n" + json.dumps([good_reply()]) + "\n```", "not an object"),
    (json.dumps({"name": "x"}), "missing keys"),
    (json.dumps(good_reply(tech_stack="Python")), "`tech_stack` must be a list"),
    (json.dumps(good_reply(entry_points=[{"what": "x"}])), "need a `path`"),
])
def test_parse_rejects_bad_replies(reply, msg):
    with pytest.raises(BriefError, match=msg):
        parse_brief_reply(reply, KNOWN)


def test_decoder_recursion_limit_is_a_retryable_brief_error():
    with patch("showcase.agents.analyzer.brief.json.loads", side_effect=RecursionError):
        with pytest.raises(BriefError, match="not valid JSON"):
            parse_brief_reply("{}", KNOWN)


@pytest.mark.parametrize("key,value", [
    ("name", 42), ("one_liner", ["A chat app"]), ("problem", None), ("audience", {}),
    ("tech_stack", ["Python", False]), ("notable", [" "]), ("how_to_run", [["npm start"]]),
    ("open_questions", [{"question": "Which database?"}]),
])
def test_rejects_non_text_fields_before_rendering(key, value):
    with pytest.raises(BriefError, match=key):
        parse_brief_reply(json.dumps(good_reply(**{key: value})), KNOWN)


def test_invalid_audience_never_leaves_a_partially_written_brief(tmp_path):
    ingest, cm = make_repo(tmp_path)
    model = FakeLLM([json.dumps(good_reply(audience=None))] * 2)
    log = UsageLog.for_job(tmp_path, budget_usd=1)
    with pytest.raises(BriefError, match="audience"):
        generate_brief(tmp_path, tmp_path, ingest, cm, model, log)
    assert len(model.prompts) == 2
    assert not (tmp_path / "brief.json").exists()
    assert not (tmp_path / "brief.md").exists()


@pytest.mark.parametrize("step", ["app/main.py", " `./app/main.py`. ", "   ", ["app/main.py"]])
def test_workflow_steps_must_explain_an_action(step):
    with pytest.raises(BriefError, match="how_it_works"):
        parse_brief_reply(json.dumps(good_reply(how_it_works=[step])), KNOWN)


def test_unknown_workflow_can_be_left_empty():
    reply = good_reply(how_it_works=[], open_questions=["What starts the server?"])
    assert parse_brief_reply(json.dumps(reply), KNOWN)["how_it_works"] == []


def test_retry_asks_for_an_explanation_instead_of_a_filename(tmp_path):
    ingest, cm = make_repo(tmp_path)
    bad = good_reply(how_it_works=["app/main.py"])
    model = FakeLLM([json.dumps(bad), json.dumps(good_reply())])
    log = UsageLog.for_job(tmp_path, budget_usd=1)
    brief = generate_brief(tmp_path, tmp_path, ingest, cm, model, log)
    assert "Explain what the file does" in model.prompts[1][-1].content
    assert brief["how_it_works"] == good_reply()["how_it_works"]


def test_render_markdown():
    md = render_brief_md(parse_brief_reply(json.dumps(good_reply()), KNOWN))
    assert md.startswith("# Chatty\n\n_A tiny chat server._")
    assert "| Storage | `app/db.py` | DB |" in md
    assert "- `app/main.py` — python -m app.main" in md
    assert "1. pip install -r requirements.txt" in md
    assert "## Removed claims" in md and "`server.py`" in md
