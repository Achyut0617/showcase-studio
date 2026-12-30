"""Read-only helpers for comparing a release with the reviewed files."""

import os
import stat
import zipfile
import zlib
from collections.abc import Callable
from hashlib import file_digest, sha256
from pathlib import Path

from showcase.agents.preview_bundle import PREVIEW_ARTIFACTS, artifact_details
from showcase.agents.production import editions, preview_folder
from showcase.core.job import Job

RELEASE_FILES = (*PREVIEW_ARTIFACTS, "review.json", "review.html")


def release_inventory(job: Job) -> dict[str, dict]:
    """Only these reviewed members may leave a job in a release archive."""
    root = preview_folder(job)
    return {
        (folder / name).relative_to(root).as_posix(): artifact_details(folder / name)
        for folder in editions(job)
        for name in RELEASE_FILES
    }



def checked_members(bundle: zipfile.ZipFile, expected: dict) -> list[zipfile.ZipInfo]:
    """Reject ambiguous or unexpected paths; no extraction is ever performed."""
    entries = bundle.infolist()
    if any(entry.orig_filename != entry.filename for entry in entries):
        raise ValueError("Release contains an ambiguous member name")
    names = [entry.filename for entry in entries]
    if len(names) != len(set(names)):
        raise ValueError("Release contains duplicate member names")
    missing = set(expected) - set(names)
    unexpected = set(names) - set(expected)
    if missing or unexpected:
        detail = []
        if missing:
            detail.append("missing " + ", ".join(sorted(missing)))
        if unexpected:
            detail.append("unexpected " + ", ".join(repr(name) for name in sorted(unexpected)))
        raise ValueError("Release inventory differs: " + "; ".join(detail))
    return entries



def check_member(entry: zipfile.ZipInfo) -> None:
    """Allow only regular, unencrypted files using supported compression."""
    name = entry.filename
    file_type = stat.S_IFMT(entry.external_attr >> 16)
    if entry.is_dir() or file_type not in (0, stat.S_IFREG):
        raise ValueError(f"Release member is not a regular file: {name}")
    if entry.flag_bits & 1:
        raise ValueError(f"Release member is encrypted: {name}")
    if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise ValueError(f"Unsupported release compression: {name}")


def verify_member(bundle: zipfile.ZipFile, entry: zipfile.ZipInfo, expected: dict) -> None:
    """Read exactly the approved number of bytes and check the stored digest."""
    check_member(entry)
    name = entry.filename
    if entry.file_size != expected["bytes"]:
        raise ValueError(f"Release member size changed: {name}")
    digest = sha256()
    count = 0
    with bundle.open(entry) as stream:
        while chunk := stream.read(1024 * 1024):
            count += len(chunk)
            if count > expected["bytes"]:
                raise ValueError(f"Release member size changed: {name}")
            digest.update(chunk)
    if count != expected["bytes"] or digest.hexdigest() != expected["sha256"]:
        raise ValueError(f"Release member checksum changed: {name}")



def verify_archive(path: Path, expected: dict) -> dict:
    """Check a ZIP without extracting, executing or trusting its member paths."""
    def check(bundle: zipfile.ZipFile) -> None:
        for entry in checked_members(bundle, expected):
            verify_member(bundle, entry, expected[entry.filename])

    details, _ = scan_archive(path, check)
    return details


def _identity(info: os.stat_result) -> tuple:
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def scan_archive(path: Path, check: Callable[[zipfile.ZipFile], object]) -> tuple[dict, object]:
    """Run a read-only check and fingerprint the same open ZIP."""
    try:
        original = path.lstat()
        if not stat.S_ISREG(original.st_mode):
            raise ValueError("Release archive missing or not a regular file")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        flags |= getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or _identity(before) != _identity(original):
                raise ValueError("Release archive changed during verification")
            with zipfile.ZipFile(stream) as bundle:
                result = check(bundle)
            stream.seek(0)
            digest = file_digest(stream, "sha256").hexdigest()
            after = path.lstat()
            if (not stat.S_ISREG(after.st_mode)
                    or _identity(before) != _identity(after)
                    or _identity(before) != _identity(os.fstat(stream.fileno()))):
                raise ValueError("Release archive changed during verification")
            return {"bytes": before.st_size, "sha256": digest}, result
    except (OSError, zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError,
            zlib.error) as exc:
        raise ValueError(f"Could not read release archive: {exc}") from exc
