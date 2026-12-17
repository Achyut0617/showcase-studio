from pathlib import Path

import pytest

from showcase.agents.runner.sandbox import SandboxLimits, docker_run_args, sandbox_user


def pairs(args):
    return list(zip(args, args[1:], strict=False))


def test_default_args_are_locked_down(tmp_path):
    args = docker_run_args("showcase-sandbox:base", tmp_path, ["python", "-V"])
    assert args[:3] == ["docker", "run", "--rm"]
    p = pairs(args)
    assert ("--network", "none") in p
    assert ("--memory", "4g") in p
    assert ("--cpus", "2.0") in p
    assert ("--pids-limit", "256") in p
    assert ("--cap-drop", "ALL") in p
    assert ("--security-opt", "no-new-privileges") in p
    assert ("--user", "runner") in p
    assert args[-3:] == ["showcase-sandbox:base", "python", "-V"]


def test_network_can_be_enabled(tmp_path):
    args = docker_run_args("img", tmp_path, ["true"], SandboxLimits(network=True))
    assert "--network" not in args


def test_only_input_dir_is_mounted_even_with_spaces(tmp_path):
    job_input = tmp_path / "my jobs" / "input"
    job_input.mkdir(parents=True)
    args = docker_run_args("img", job_input, ["true"])
    mounts = [b for a, b in pairs(args) if a == "-v"]
    assert mounts == [f"{job_input.resolve()}:/work"]


def test_relative_input_dir_is_made_absolute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("input").mkdir()
    args = docker_run_args("img", Path("input"), ["true"])
    mounts = [b for a, b in pairs(args) if a == "-v"]
    assert mounts == [f"{(tmp_path / 'input').resolve()}:/work"]


def test_root_filesystem_is_read_only_by_default(tmp_path):
    args = docker_run_args("img", tmp_path, ["true"])
    assert "--read-only" in args
    assert ("--tmpfs", "/tmp:rw,size=512m") in pairs(args)


def test_read_only_can_be_disabled(tmp_path):
    args = docker_run_args("img", tmp_path, ["true"], SandboxLimits(read_only=False))
    assert "--read-only" not in args and "--tmpfs" not in args


def test_image_keeps_tool_caches_in_writable_tmp():
    from pathlib import Path

    dockerfile = (Path(__file__).parents[3] / "sandbox" / "Dockerfile").read_text()
    for setting in ("PIP_NO_CACHE_DIR=1", "XDG_CACHE_HOME=/tmp/", "npm_config_cache=/tmp/",
                    "npm_config_store_dir=/tmp/", "YARN_CACHE_FOLDER=/tmp/"):
        assert setting in dockerfile
    assert "PYTHONDONTWRITEBYTECODE=1" in dockerfile


@pytest.mark.parametrize(
    "kwargs", [{"cpus": 0}, {"cpus": -1.5}, {"pids": 0}, {"memory": "lots"}, {"memory": "0g"}]
)
def test_bad_limits_are_rejected(kwargs):
    with pytest.raises(ValueError):
        SandboxLimits(**kwargs)


def test_memory_accepts_docker_units():
    for memory in ("512m", "4g", "2G", "1048576"):
        assert SandboxLimits(memory=memory).memory == memory


def test_tmp_size_is_configurable(tmp_path):
    args = docker_run_args("img", tmp_path, ["true"], SandboxLimits(tmp_size="2g"))
    assert ("--tmpfs", "/tmp:rw,size=2g") in pairs(args)


def test_default_tmp_size_is_512m(tmp_path):
    assert ("--tmpfs", "/tmp:rw,size=512m") in pairs(docker_run_args("img", tmp_path, ["true"]))


def test_bad_tmp_size_is_rejected():
    with pytest.raises(ValueError):
        SandboxLimits(tmp_size="big")


def test_env_vars_are_passed_explicitly(tmp_path):
    args = docker_run_args("img", tmp_path, ["true"], env={"APP_ENV": "demo", "PORT": "8000"})
    p = pairs(args)
    assert ("-e", "APP_ENV=demo") in p and ("-e", "PORT=8000") in p
    assert args.index("-e") < args.index("img")


def test_no_env_means_no_env_flags(tmp_path):
    assert "-e" not in docker_run_args("img", tmp_path, ["true"])


@pytest.mark.parametrize("name", ["", "1ABC", "A-B", "A=B", "A B"])
def test_bad_env_names_are_rejected(tmp_path, name):
    with pytest.raises(ValueError):
        docker_run_args("img", tmp_path, ["true"], env={name: "x"})


def test_runs_as_runner_by_default(tmp_path):
    args = docker_run_args("img", tmp_path, ["true"])
    assert args[args.index("--user") + 1] == "runner"


def test_user_can_be_a_uid_and_gid(tmp_path):
    args = docker_run_args("img", tmp_path, ["true"], SandboxLimits(user="1001:121"))
    assert args[args.index("--user") + 1] == "1001:121"


@pytest.mark.parametrize("user", ["root", "0", "0:0", "1000:", "a b", "--privileged"])
def test_root_and_odd_users_are_refused(user):
    with pytest.raises(ValueError):
        SandboxLimits(user=user)


def test_sandbox_user_is_runner_off_linux(tmp_path):
    assert sandbox_user(tmp_path, platform="darwin") == "runner"
    assert sandbox_user(tmp_path, platform="win32") == "runner"


def test_sandbox_user_on_linux_is_the_folder_owner(tmp_path, monkeypatch):
    class St:
        st_uid, st_gid = 1001, 121
    monkeypatch.setattr(Path, "stat", lambda self, **kw: St())
    assert sandbox_user(tmp_path, platform="linux") == "1001:121"


def test_sandbox_user_never_takes_root_from_the_folder(tmp_path, monkeypatch):
    class St:
        st_uid, st_gid = 0, 0
    monkeypatch.setattr(Path, "stat", lambda self, **kw: St())
    assert sandbox_user(tmp_path, platform="linux") == "runner"


def test_sandbox_user_for_a_missing_folder_is_runner(tmp_path):
    assert sandbox_user(tmp_path / "gone", platform="linux") == "runner"


def test_a_job_network_replaces_none(tmp_path):
    args = docker_run_args("img", tmp_path, ["true"], SandboxLimits(network_name="showcase-job1"))
    assert ("--network", "showcase-job1") in pairs(args)
    assert ("--network", "none") not in pairs(args)


def test_full_network_ignores_the_job_network(tmp_path):
    limits = SandboxLimits(network=True, network_name="showcase-job1")
    assert "--network" not in docker_run_args("img", tmp_path, ["true"], limits)


@pytest.mark.parametrize("name", ["host", "bridge", "none", "", "-x", "a b"])
def test_host_and_odd_networks_are_refused(name):
    with pytest.raises(ValueError):
        SandboxLimits(network_name=name)
