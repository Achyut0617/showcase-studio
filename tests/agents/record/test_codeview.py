import os

import pytest

from showcase.agents.record.codeview import CodeViewError, excerpt, read_repo_file


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    (r / "app").mkdir(parents=True)
    (r / "app" / "main.py").write_text("import os\n\n\ndef main():\n    return 1\n")
    (tmp_path / "secret.txt").write_text("key")
    return r


def test_reads_a_file_inside_the_repo(repo):
    assert read_repo_file(repo, "app/main.py").startswith("import os")


@pytest.mark.parametrize("rel, msg", [
    ("../secret.txt", "outside the repo"),
    ("/etc/passwd", "inside the repo"),
    ("", "inside the repo"),
    ("app/nope.py", "not a file"),
    ("app", "not a file"),
])
def test_refuses_paths_it_should_not_read(repo, rel, msg):
    with pytest.raises(CodeViewError, match=msg):
        read_repo_file(repo, rel)


def test_refuses_a_symlink_out_and_binary_files(repo, tmp_path):
    os.symlink(tmp_path / "secret.txt", repo / "link.txt")
    with pytest.raises(CodeViewError, match="outside"):
        read_repo_file(repo, "link.txt")
    (repo / "logo.png").write_bytes(b"\x89PNG\x00\x00")
    with pytest.raises(CodeViewError, match="binary"):
        read_repo_file(repo, "logo.png")


def test_the_excerpt_starts_just_above_the_first_definition():
    text = "\n".join([f"import m{i}" for i in range(10)] + ["", "", "def run():", "    go()"])
    first, lines = excerpt(text)
    assert first == 11 and lines[2] == "def run():"


def test_no_definition_shows_the_top_without_trailing_blanks():
    first, lines = excerpt("a = 1\nb = 2\n\n\n", lines=10)
    assert first == 1 and lines == ["a = 1", "b = 2"]
