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
