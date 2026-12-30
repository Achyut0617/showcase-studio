import io
import zipfile

import pytest

from showcase.agents import unpack_release
from tests.agents.test_portable_release import write_zip


def test_copy_member_streams_and_refuses_overwrite(tmp_path, monkeypatch):
    archive = tmp_path / "release.zip"
    write_zip(archive, {"showcase.mp4": b"abcdefgh"})
    target = tmp_path / "movie.mp4"
    monkeypatch.setattr(unpack_release, "CHUNK_BYTES", 2)
    with zipfile.ZipFile(archive) as bundle:
        entry = bundle.getinfo("showcase.mp4")
        unpack_release.copy_member(bundle, entry, target)
        assert target.read_bytes() == b"abcdefgh"
        with pytest.raises(FileExistsError):
            unpack_release.copy_member(bundle, entry, target)
    assert target.read_bytes() == b"abcdefgh"


@pytest.mark.parametrize("content", [b"x", b"12345"])
def test_copy_checks_declared_size(tmp_path, monkeypatch, content):
    archive = tmp_path / "release.zip"
    write_zip(archive, {"showcase.mp4": b"abc"})
    with zipfile.ZipFile(archive) as bundle:
        entry = bundle.getinfo("showcase.mp4")
        monkeypatch.setattr(bundle, "open", lambda *args: io.BytesIO(content))
        with pytest.raises(ValueError, match="size changed"):
            unpack_release.copy_member(bundle, entry, tmp_path / "movie.mp4")
