import subprocess

from showcase.agents.runner.availability import sandbox_ready


def runner_failing_on(word=None, raises=None):
    seen = []

    def run(args, **kw):
        seen.append(args)
        if raises:
            raise raises
        code = 1 if word and word in args else 0
        return subprocess.CompletedProcess(args, code, "", "")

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
