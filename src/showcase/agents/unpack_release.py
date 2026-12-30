"""Stage checked package files without using archive-supplied extraction paths."""

import shutil
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from showcase.agents.portable_release import (
    DEFAULT_MAX_UNPACKED_BYTES,
    package_result,
    validate_expected_digest,
    verify_bundle,
)
from showcase.agents.release_check import RELEASE_FILES, check_member, scan_archive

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


def unpack_package(
    path: Path, destination: Path, *, expected_sha256: str | None = None,
    max_unpacked_bytes: int = DEFAULT_MAX_UNPACKED_BYTES,
) -> dict:
    """Verify, stage and publish only the known release members, never an existing folder."""
    validate_expected_digest(expected_sha256)
    if destination.exists() or destination.is_symlink():
        raise ValueError(f"Destination already exists: {destination}")
    if not destination.parent.is_dir():
        raise ValueError(f"Destination parent must already exist: {destination.parent}")

    with TemporaryDirectory(prefix=".showcase-unpack-", dir=destination.parent) as temporary:
        staged = Path(temporary)

        def check(bundle: zipfile.ZipFile) -> dict:
            details = verify_bundle(bundle, max_unpacked_bytes)
            prefixes = ("", "highlight/") if "highlight" in details["editions"] else ("",)
            for prefix in prefixes:
                if prefix:
                    (staged / "highlight").mkdir()
                for name in RELEASE_FILES:
                    member = prefix + name
                    copy_member(bundle, bundle.getinfo(member), staged / member)
            return details

        archive, summaries = scan_archive(path, check)
        result = package_result(path, archive, summaries, expected_sha256)
        members = list(RELEASE_FILES)
        if "highlight" in result["editions"]:
            members.extend("highlight/" + name for name in RELEASE_FILES)
        publish_staged(staged, destination, members)

    pages = {"main": str(destination / "review.html")}
    if "highlight" in result["editions"]:
        pages["highlight"] = str(destination / "highlight/review.html")
    return {**result, "destination": str(destination), "review_pages": pages}
