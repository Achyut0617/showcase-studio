from showcase.agents.runner.availability import Readiness
from showcase.core.doctor import report, run_checks


def checks(tools=("git", "ffmpeg", "ffprobe", "espeak-ng", "deepFilter"),
           modules=("numpy",), box=True, version=(3, 12), env=None):
    return run_checks(
        which=lambda n: f"/bin/{n}" if n in tools else None,
        has_module=lambda m: m in modules,
        sandbox=lambda _i: Readiness(True, "ready") if box
        else Readiness(False, "docker is not installed", "install Docker"),
        version=version,
        environ={"GEMINI_API_KEY": "test-key"} if env is None else env,
    )


def test_all_present():
    text, healthy = report(checks())
    assert healthy
    assert "MISSING" not in text and "optional features off" not in text


def test_missing_optional_tools_still_healthy_and_list_fixes():
    text, healthy = report(checks(tools=("git",), modules=(), box=False, env={}))
    assert healthy
    assert "[optional] sandbox" in text and "fix: install Docker" in text
    assert "sandbox, llm, ffmpeg, ffprobe, espeak-ng, numpy, deepfilter" in text


def test_missing_git_is_unhealthy():
    text, healthy = report(checks(tools=()))
    assert not healthy and "[MISSING ] git" in text


def test_old_python_is_unhealthy():
    _text, healthy = report(checks(version=(3, 10)))
    assert not healthy


def test_llm_check_names_the_model_and_how_to_get_a_key():
    text, healthy = report(checks(env={"SHOWCASE_LLM_MODEL": "gemini-2.5-flash-lite"}))
    assert healthy
    assert "[optional] llm" in text and "gemini-2.5-flash-lite" in text
    assert "GEMINI_API_KEY=<key> to .env" in text


def test_llm_check_ok_with_a_key_and_never_prints_it():
    text, _ = report(checks(env={"GEMINI_API_KEY": "secret-123"}))
    assert "[ok      ] llm" in text and "gemini-3.5-flash-lite" in text
    assert "secret-123" not in text


def test_llm_check_accepts_google_api_key():
    text, _ = report(checks(env={"GOOGLE_API_KEY": "g-key"}))
    assert "[ok      ] llm" in text and "g-key" not in text


def test_json_report_lists_what_is_missing_by_name():
    from showcase.core.doctor import report_json

    data, healthy = report_json(checks(tools=("ffmpeg",), modules=(), env={}))
    assert not healthy
    assert data["missing_required"] == ["git"]
    assert data["optional_off"] == ["llm", "ffprobe", "espeak-ng", "numpy", "deepfilter"]
    full, _ = report_json(checks())
    assert full["missing_required"] == [] and full["optional_off"] == []
