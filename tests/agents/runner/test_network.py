import subprocess

from showcase.agents.runner.network import job_network, network_name


def fake(create_rc=0, raises=None):
    calls = []

    def runner(args, **kwargs):
        calls.append(args)
        if raises and args[2] == "create":
            raise raises
        rc = create_rc if args[2] == "create" else 0
        return subprocess.CompletedProcess(args, rc, "", "")

    runner.calls = calls
    return runner


def test_name_is_safe_for_docker():
    assert network_name("NearbyConnect-20261217-223000") == "showcase-nearbyconnect-20261217-223000"
    assert network_name("my app/v2!") == "showcase-my-app-v2"
    assert network_name("???") == "showcase-job"
    assert len(network_name("x" * 200)) == 63


def test_network_is_internal_and_removed_after():
    r = fake()
    with job_network("demo", runner=r) as name:
        assert name == "showcase-demo"
        assert r.calls == [["docker", "network", "create", "--internal", "showcase-demo"]]
    assert r.calls[-1] == ["docker", "network", "rm", "showcase-demo"]


def test_removed_even_when_the_body_fails():
    r = fake()
    try:
        with job_network("demo", runner=r):
            raise RuntimeError("step blew up")
    except RuntimeError:
        pass
    assert r.calls[-1][:3] == ["docker", "network", "rm"]


def test_no_network_when_docker_refuses():
    r = fake(create_rc=1)
    with job_network("demo", runner=r) as name:
        assert name is None
    assert len(r.calls) == 1


def test_no_network_when_docker_is_missing():
    with job_network("demo", runner=fake(raises=OSError("no docker"))) as name:
        assert name is None
