import subprocess

from showcase.agents.runner.availability import sandbox_ready


def runner_failing_on(word=None, raises=None, stderr=""):
    seen = []

    def run(args, **kw):
        seen.append(args)
        if raises and (not word or word in args):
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
    run = runner_failing_on("inspect", stderr="Error response from daemon: No such image: sandbox")
    result = sandbox_ready(which=has_docker, runner=run)
    assert not result.ok and "showcase-sandbox:base" in result.reason
    assert result.fix == "make sandbox"


def test_missing_custom_image_does_not_suggest_building_default_or_reveal_registry():
    image = "private.example.com/demo:latest"
    run = runner_failing_on("inspect", stderr=f"Error: No such object: {image}")
    result = sandbox_ready(image, which=has_docker, runner=run)
    assert run.seen[-1][-1] == image
    assert not result.ok and "SHOWCASE_SANDBOX_IMAGE" in result.fix
    assert "make sandbox" not in result.fix and image not in str(result)


def test_failed_inspection_does_not_imply_missing_image():
    for error in ("", "Cannot connect to the Docker daemon at /private/docker.sock"):
        result = sandbox_ready(which=has_docker, runner=runner_failing_on("inspect", stderr=error))
        assert not result.ok and "inspect" in result.reason
        assert "docker info" in result.fix and "private" not in str(result)


def test_docker_hanging_is_not_ready():
    hung = runner_failing_on(raises=subprocess.TimeoutExpired(["docker"], 20))
    result = sandbox_ready(which=has_docker, runner=hung)
    assert not result.ok and "docker info timed out" in result.reason
    assert len(hung.seen) == 1


def test_image_timeout_is_not_a_missing_image():
    hung = runner_failing_on("inspect", raises=subprocess.TimeoutExpired(["docker"], 20))
    result = sandbox_ready(which=has_docker, runner=hung)
    assert not result.ok and "image inspect timed out" in result.reason
    assert "docker info" in result.fix and "make sandbox" not in result.fix


def test_docker_launch_failure_hides_the_executable_path():
    run = runner_failing_on(raises=PermissionError("cannot execute /private/docker"))
    result = sandbox_ready(which=has_docker, runner=run)
    assert not result.ok and "CLI" in result.reason and "docker --version" in result.fix
    assert "private" not in str(result)


def test_ready():
    run = runner_failing_on()
    r = sandbox_ready(which=has_docker, runner=run)
    assert r.ok and r.reason == "ready"
    assert run.seen[-1][:3] == ["docker", "image", "inspect"]
