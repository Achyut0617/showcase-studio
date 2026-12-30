"""Stage checked package files without using archive-supplied extraction paths."""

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
