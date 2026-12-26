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


def test_refuses_a_symlink_out(repo, tmp_path):
    try:
        os.symlink(tmp_path / "secret.txt", repo / "link.txt")
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows did not grant symlink creation")
        raise
    with pytest.raises(CodeViewError, match="outside"):
        read_repo_file(repo, "link.txt")


def test_refuses_binary_files(repo):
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


def test_line_numbers_line_up():
    from showcase.agents.record.codeview import numbered
    assert numbered(9, ["a", "b"]) == [" 9 \u2502 a", "10 \u2502 b"]


def test_a_code_clip_shows_the_path_then_the_numbered_excerpt(repo):
    from showcase.agents.record.codeview import REVEAL_SECONDS, code_clip
    cast = code_clip(repo, "app/main.py", seconds=10.0)
    text = "".join(t for _, t in cast.events)
    assert text.startswith("\u2500\u2500 app/main.py \u2500\u2500\r\n")
    assert "2 \u2502\r\n" in text and "4 \u2502 def main():" in text
    shown_by = max(t for t, x in cast.events if x)
    assert shown_by <= REVEAL_SECONDS + 0.2 and cast.duration == 10.0
    assert cast.title == "app/main.py"
