"""Stage checked package files without using archive-supplied extraction paths."""

import shutil
import zipfile
from pathlib import Path

from showcase.agents.release_check import check_member

CHUNK_BYTES = 1024 * 1024


def copy_member(bundle: zipfile.ZipFile, entry: zipfile.ZipInfo, target: Path) -> None:
    """Write a single regular member to an explicit new file, with a byte bound."""
    check_member(entry)
    count = 0
    with bundle.open(entry) as stream, target.open("xb") as output:
        while chunk := stream.read(CHUNK_BYTES):
            count += len(chunk)
            if count > entry.file_size:
                raise ValueError(f"Release member size changed: {entry.filename}")
            output.write(chunk)
    if count != entry.file_size:
        raise ValueError(f"Release member size changed: {entry.filename}")


def publish_staged(staged: Path, destination: Path, members: list[str]) -> None:
    """Copy staged files into a new directory, rolling back our own writes on error."""
    destination.mkdir()
    files = []
    folders = []
    try:
        # Only fixed names supplied by the verified package layout reach this function.
        for member in members:
            target = destination / member
            if target.parent != destination and target.parent not in folders:
                target.parent.mkdir()
                folders.append(target.parent)
            with (staged / member).open("rb") as source, target.open("xb") as output:
                files.append(target)
                shutil.copyfileobj(source, output, length=CHUNK_BYTES)
    except BaseException:
        # Never remove a pre-existing directory or files we did not create.
        for path in reversed(files):
            try:
                path.unlink()
            except OSError:
                pass
        for path in [*reversed(folders), destination]:
            try:
                path.rmdir()
            except OSError:
                pass
        raise
