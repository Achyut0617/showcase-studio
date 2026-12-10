from showcase.agents.runner.availability import Readiness
from showcase.core.doctor import report, run_checks


def checks(tools=("git", "ffmpeg", "deepFilter"), modules=("numpy",), box=True,
           version=(3, 12)):
    return run_checks(
        which=lambda n: f"/bin/{n}" if n in tools else None,
        has_module=lambda m: m in modules,
        sandbox=lambda _i: Readiness(True, "ready") if box
        else Readiness(False, "docker is not installed", "install Docker"),
        version=version,
    )


def test_all_present():
    text, healthy = report(checks())
    assert healthy
    assert "MISSING" not in text and "optional features off" not in text


def test_missing_optional_tools_still_healthy_and_list_fixes():
    text, healthy = report(checks(tools=("git",), modules=(), box=False))
    assert healthy
    assert "[optional] sandbox" in text and "fix: install Docker" in text
    assert "optional features off: sandbox, ffmpeg, numpy, deepfilter" in text


def test_missing_git_is_unhealthy():
    text, healthy = report(checks(tools=()))
    assert not healthy and "[MISSING ] git" in text


def test_old_python_is_unhealthy():
    _text, healthy = report(checks(version=(3, 10)))
    assert not healthy
