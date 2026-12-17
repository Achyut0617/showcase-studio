import subprocess

from showcase.agents.runner.execute import run_step, step_args, tail
from showcase.agents.runner.plan import PlannedStep
from showcase.agents.runner.sandbox import SandboxLimits


def fake(returncode=0, stdout="", stderr="", raises=None):
    calls = []

    def runner(args, **kwargs):
        calls.append((args, kwargs))
        if raises:
            raise raises
        return subprocess.CompletedProcess(args, returncode, stdout, stderr)

    runner.calls = calls
    return runner


def step(kind="run", command="python app.py"):
    return PlannedStep(command, kind, "requirements.txt")


def test_install_gets_network_run_does_not(tmp_path):
    install = step_args(step("install", "pip install -r requirements.txt"), tmp_path, "img",
                        SandboxLimits(), 60)
    run = step_args(step("run"), tmp_path, "img", SandboxLimits(), 60)
    assert "--network" not in install
    assert "--network" in run


def test_command_runs_in_the_repo_under_a_time_limit(tmp_path):
    args = step_args(step(), tmp_path, "img", SandboxLimits(), 90)
    assert args[-6:] == ["timeout", "--kill-after=5", "90", "bash", "-c",
                         "cd /work/repo && python app.py"]
    assert "PYTHONUSERBASE=/work/.pyuser" in args


def test_ok_step(tmp_path):
    r = run_step(step(), tmp_path, "img", runner=fake(0, "hello\n"))
    assert (r.status, r.exit_code, r.stdout_tail) == ("ok", 0, "hello")


def test_failed_step_keeps_the_error_tail(tmp_path):
    r = run_step(step(), tmp_path, "img", runner=fake(1, "", "Traceback\nKeyError: 'x'\n"))
    assert r.status == "failed"
    assert r.stderr_tail.endswith("KeyError: 'x'")


def test_server_still_running_at_the_limit_counts_as_started(tmp_path):
    assert run_step(step("run"), tmp_path, "img", runner=fake(124)).status == "still_running"
    assert run_step(step("test"), tmp_path, "img", runner=fake(124)).status == "timeout"


def test_docker_hanging_is_a_timeout_not_a_crash(tmp_path):
    hung = fake(raises=subprocess.TimeoutExpired(["docker"], 1, output=b"part"))
    r = run_step(step(), tmp_path, "img", runner=hung)
    assert (r.status, r.exit_code, r.stdout_tail) == ("timeout", None, "part")


def test_missing_docker_binary_is_an_error_result(tmp_path):
    r = run_step(step(), tmp_path, "img", runner=fake(raises=FileNotFoundError("docker")))
    assert r.status == "error"


def test_tail_keeps_the_last_lines():
    assert tail("\n".join(str(i) for i in range(100)), lines=3) == "97\n98\n99"


def test_tail_drops_colour_codes():
    coloured = "\x1b[32m3 passed\x1b[0m in 0.1s\n\x1b[1;31mERR!\x1b[0m"
    assert tail(coloured) == "3 passed in 0.1s\nERR!"


def test_tail_keeps_only_the_last_frame_of_a_progress_bar():
    bar = "".join(f"\rDownloading {i}%" for i in range(0, 101, 10))
    out = tail(f"start\r\n{bar}\ndone", lines=3)
    assert out == "start\nDownloading 100%\ndone"


def test_steps_ask_tools_for_plain_quiet_output(tmp_path):
    args = step_args(step(), tmp_path, "img", SandboxLimits(), 60)
    env = {args[i + 1] for i, a in enumerate(args) if a in ("-e", "--env")}
    for setting in ("NO_COLOR=1", "PIP_DISABLE_PIP_VERSION_CHECK=1", "npm_config_fund=false"):
        assert setting in env


def test_home_is_the_writable_tmpfs(tmp_path):
    args = step_args(step(), tmp_path, "img", SandboxLimits(user="1001:121"), 60)
    assert "HOME=/tmp" in args


def test_our_pyuser_is_outside_the_project(tmp_path):
    """A project that ships its own .pyuser folder cannot clash with the install target."""
    (tmp_path / "repo" / ".pyuser").mkdir(parents=True)
    args = step_args(step("install", "pip install -r requirements.txt"), tmp_path, "img",
                     SandboxLimits(), 60)
    script = args[-1]
    assert script.startswith("cd /work/repo && ")
    assert "PYTHONUSERBASE=/work/.pyuser" in args
    assert not "/work/.pyuser".startswith("/work/repo/")
