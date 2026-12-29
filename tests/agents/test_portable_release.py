import zipfile

import pytest

from showcase.agents.portable_release import package_editions
from showcase.agents.release_check import RELEASE_FILES


def write_zip(path, entries):
    with zipfile.ZipFile(path, "w") as bundle:
        for name, content in entries.items():
            bundle.writestr(name, content)


def test_complete_package_layout(tmp_path):
    archive = tmp_path / "portable.zip"
    entries = {name: b"test" for name in RELEASE_FILES}
    write_zip(archive, entries)
    with zipfile.ZipFile(archive) as bundle:
        assert package_editions(bundle) == ("",)
    entries.update({f"highlight/{name}": b"test" for name in RELEASE_FILES})
    write_zip(archive, entries)
    with zipfile.ZipFile(archive) as bundle:
        assert package_editions(bundle) == ("", "highlight/")


@pytest.mark.parametrize("extra", ["highlight/showcase.mp4", "../report", "raw.log"])
def test_package_rejects_incomplete_highlight_or_extra_members(tmp_path, extra):
    archive = tmp_path / "portable.zip"
    entries = {name: b"test" for name in RELEASE_FILES}
    entries[extra] = b"extra"
    write_zip(archive, entries)
    with zipfile.ZipFile(archive) as bundle:
        with pytest.raises(ValueError, match="inventory differs"):
            package_editions(bundle)



def test_read_text_member_is_bounded_and_utf8(tmp_path, monkeypatch):
    from showcase.agents import portable_release

    archive = tmp_path / "portable.zip"
    monkeypatch.setattr(portable_release, "MAX_TEXT_BYTES", 8)
    write_zip(archive, {"short": b"data", "large": b"x" * 9, "binary": b"\xff"})
    with zipfile.ZipFile(archive) as bundle:
        assert portable_release.read_text_member(bundle, "short") == "data"
        with pytest.raises(ValueError, match="exceeds"):
            portable_release.read_text_member(bundle, "large")
        with pytest.raises(ValueError, match="UTF-8"):
            portable_release.read_text_member(bundle, "binary")
