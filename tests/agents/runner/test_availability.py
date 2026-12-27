import subprocess

from showcase.agents.runner.availability import sandbox_ready


def runner_failing_on(word=None, raises=None, stderr=""):
    seen = []

    def run(args, **kw):
        seen.append(args)
        if raises:
            raise raises
        code = 1 if word and word in args else 0
        return subprocess.CompletedProcess(args, code, "", stderr)

    run.seen = seen
    return run


def has_docker(_name):
    return "/usr/bin/docker"


def test_no_docker_binary():
    r = sandbox_ready(which=lambda _n: None, runner=runner_failing_on())
    assert not r.ok and "not installed" in r.reason


def test_daemon_down():
    r = sandbox_ready(which=has_docker, runner=runner_failing_on("info"))
    assert not r.ok and "daemon" in r.reason


def test_config_access_error_takes_priority_over_daemon_failure_without_leaking_paths():
    warning = (r"WARNING: Error loading config file: open C:\Users\private\.docker\config.json: "
               "Access is denied.\nfailed to connect to the docker API")
    run = runner_failing_on("info", stderr=warning)
    result = sandbox_ready(which=has_docker, runner=run)
    assert not result.ok and "configuration" in result.reason
    assert "config.json" in result.fix and "private" not in str(result)
    assert len(run.seen) == 1


def test_permission_denied_during_image_check_does_not_suggest_a_build():
    run = runner_failing_on("inspect", stderr="permission denied on /private/docker.sock")
    result = sandbox_ready(which=has_docker, runner=run)
    assert not result.ok and "denied" in result.reason
    assert "permissions" in result.fix and "private" not in str(result)


def test_warning_alone_does_not_block_a_successful_check():
    warning = "WARNING: Error loading config file: open config.json: permission denied"
    assert sandbox_ready(which=has_docker, runner=runner_failing_on(stderr=warning)).ok


def test_image_not_built_points_at_make_sandbox():
    r = sandbox_ready("my-img", which=has_docker, runner=runner_failing_on("inspect"))
    assert not r.ok and "my-img" in r.reason and r.fix == "make sandbox"


def test_docker_hanging_is_not_ready():
    hung = runner_failing_on(raises=subprocess.TimeoutExpired(["docker"], 20))
    assert not sandbox_ready(which=has_docker, runner=hung).ok


def test_ready():
    run = runner_failing_on()
    r = sandbox_ready(which=has_docker, runner=run)
    assert r.ok and r.reason == "ready"
    assert run.seen[-1][:3] == ["docker", "image", "inspect"]
