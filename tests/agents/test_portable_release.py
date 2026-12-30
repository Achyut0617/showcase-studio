import json
import zipfile
from hashlib import sha256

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



def edition_entries(*, voice="silent", seconds=3, text="Synthetic demo", simulated=False,
                    rows=None, media=b"test media"):
    from showcase.agents.captions import captions
    from showcase.agents.preview_review import summarize_review
    from showcase.agents.review_page import render_review

    if rows is None:
        rows = [{"chapter": "Intro", "kind": "title", "text": text,
                 "seconds": seconds, "simulated": simulated, "missing": False}]
    simulated_count = sum(row["simulated"] for row in rows)
    entries = {
        "showcase.mp4": media,
        "showcase.srt": captions(rows).encode(),
        "showcase.vtt": captions(rows, web=True).encode(),
    }
    report = {
        "schema_version": 1, "voice": voice, "simulated": bool(simulated_count), "shots": rows,
        "summary": {"shot_count": len(rows), "simulated_shot_count": simulated_count,
                    "duration_seconds": sum(row["seconds"] for row in rows)},
        "artifacts": {name: {"bytes": len(data), "sha256": sha256(data).hexdigest()}
                      for name, data in entries.items()},
    }
    entries["review.json"] = json.dumps(report).encode()
    entries["review.html"] = render_review(summarize_review(report)).encode()
    return entries


def test_read_edition_validates_counts_and_inventory(tmp_path):
    from showcase.agents.portable_release import read_edition

    archive = tmp_path / "portable.zip"
    entries = edition_entries()
    write_zip(archive, entries)
    with zipfile.ZipFile(archive) as bundle:
        summary, inventory = read_edition(bundle, "")
        assert summary["duration_ms"] == 3000
        assert inventory["showcase.mp4"]["bytes"] == len(entries["showcase.mp4"])
    report = json.loads(entries["review.json"])
    report["summary"]["shot_count"] = 2
    entries["review.json"] = json.dumps(report).encode()
    write_zip(archive, entries)
    with zipfile.ZipFile(archive) as bundle:
        with pytest.raises(ValueError, match="summary disagrees"):
            read_edition(bundle, "")



def test_verify_edition_checks_media_even_when_zip_crc_is_valid(tmp_path):
    from showcase.agents.portable_release import verify_edition

    archive = tmp_path / "portable.zip"
    entries = edition_entries()
    write_zip(archive, entries)
    with zipfile.ZipFile(archive) as bundle:
        assert verify_edition(bundle, "")["shot_count"] == 1
    entries["showcase.mp4"] = b"fake media"
    write_zip(archive, entries)
    with zipfile.ZipFile(archive) as bundle:
        with pytest.raises(ValueError, match="checksum changed: showcase.mp4"):
            verify_edition(bundle, "")



def test_verify_edition_rejects_captions_even_with_updated_manifest(tmp_path):
    from showcase.agents.portable_release import verify_edition

    archive = tmp_path / "portable.zip"
    entries = edition_entries()
    changed = b"incorrect subtitles"
    entries["showcase.srt"] = changed
    report = json.loads(entries["review.json"])
    report["artifacts"]["showcase.srt"] = {
        "bytes": len(changed), "sha256": sha256(changed).hexdigest(),
    }
    entries["review.json"] = json.dumps(report).encode()
    write_zip(archive, entries)
    with zipfile.ZipFile(archive) as bundle:
        with pytest.raises(ValueError, match="Captions disagree"):
            verify_edition(bundle, "")



def test_verify_edition_refuses_modified_review_page(tmp_path):
    from showcase.agents.portable_release import verify_edition

    archive = tmp_path / "portable.zip"
    entries = edition_entries()
    entries["review.html"] += b"<script>alert(1)</script>"
    write_zip(archive, entries)
    with zipfile.ZipFile(archive) as bundle:
        with pytest.raises(ValueError, match="Review page differs"):
            verify_edition(bundle, "")



def test_highlight_must_reuse_main_shots_in_order():
    from showcase.agents.portable_release import check_highlight

    def shot(text):
        return {"chapter": "Intro", "kind": "title", "text": text,
                "seconds": 30, "simulated": False}

    main = {"duration_ms": 90000, "voice": "silent", "shot_count": 3,
            "shots": [shot("a"), shot("b"), shot("c")]}
    highlight = {"duration_ms": 60000, "voice": "silent", "shot_count": 2,
                 "shots": [shot("a"), shot("c")]}
    check_highlight(main, highlight)
    with pytest.raises(ValueError, match="ordered subset"):
        check_highlight(main, {**highlight, "shots": [shot("c"), shot("a")]})
    with pytest.raises(ValueError, match="duration"):
        check_highlight(main, {**highlight, "duration_ms": 60001})
    with pytest.raises(ValueError, match="voice"):
        check_highlight(main, {**highlight, "voice": "espeak-ng"})



def test_verify_package_distinguishes_consistency_from_hash_match(tmp_path):
    from showcase.agents.portable_release import verify_package

    archive = tmp_path / "portable.zip"
    write_zip(archive, edition_entries())
    result = verify_package(archive)
    assert result["editions"]["main"]["shot_count"] == 1
    assert result["approval_verified"] is False
    assert result["expected_sha256_matched"] is False
    assert verify_package(archive, expected_sha256=result["sha256"].upper())[
        "expected_sha256_matched"
    ] is True
    with pytest.raises(ValueError, match="does not match"):
        verify_package(archive, expected_sha256="0" * 64)
    with pytest.raises(ValueError, match="64-character"):
        verify_package(archive, expected_sha256="short")



def test_verify_package_cli_does_not_need_original_job(tmp_path, capsys):
    from showcase.cli import main

    archive = tmp_path / "portable.zip"
    write_zip(archive, edition_entries(simulated=True))
    assert main(["verify-package", str(archive)]) == 0
    assert "original job approval not checked" in capsys.readouterr().out
    assert main(["verify-package", str(archive), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["editions"]["main"]["simulated_shot_count"] == 1
    assert main(["verify-package", str(archive), "--sha256", result["sha256"]]) == 0
    assert "matches supplied SHA-256" in capsys.readouterr().out
    assert main(["verify-package", str(archive), "--sha256", "0" * 64, "--json"]) == 2
    out = capsys.readouterr()
    assert "does not match" in out.err and not out.out


def test_package_budget_is_checked_before_decompression(tmp_path, monkeypatch):
    from showcase.agents import portable_release

    archive = tmp_path / "portable.zip"
    entries = edition_entries()
    write_zip(archive, entries)
    limit = sum(map(len, entries.values()))

    def unexpected(*args):
        pytest.fail("metadata read before applying size budget")

    monkeypatch.setattr(portable_release, "read_edition", unexpected)
    with pytest.raises(ValueError, match="unpacked size limit"):
        portable_release.verify_package(archive, max_unpacked_bytes=limit - 1)
    for bad in (0, -1, True, 1.5):
        with pytest.raises(ValueError, match="positive integer"):
            portable_release.verify_package(archive, max_unpacked_bytes=bad)


def test_verify_package_reports_uncompressed_size_and_file_count(tmp_path):
    from showcase.agents.portable_release import verify_package

    archive = tmp_path / "portable.zip"
    entries = edition_entries()
    write_zip(archive, entries)
    size = sum(map(len, entries.values()))
    result = verify_package(archive, max_unpacked_bytes=size)
    assert result["unpacked_bytes"] == size
    assert result["file_count"] == len(entries)
    assert result["bytes"] == archive.stat().st_size


def test_verify_package_cli_size_limit(tmp_path, capsys):
    from showcase.cli import main

    archive = tmp_path / "portable.zip"
    entries = edition_entries()
    entries["showcase.mp4"] = b"x" * (1024 * 1024)
    write_zip(archive, entries)
    assert main(["verify-package", str(archive), "--max-unpacked-mib", "1"]) == 2
    assert "unpacked size limit" in capsys.readouterr().err
    with pytest.raises(SystemExit) as exc:
        main(["verify-package", str(archive), "--max-unpacked-mib", "0"])
    assert exc.value.code == 2


def highlight_package_entries():
    rows = [
        {"chapter": "Intro", "kind": "title", "text": text,
         "seconds": 25, "simulated": text == "Simulated", "missing": False}
        for text in ("First", "Simulated", "Last")
    ]
    main = edition_entries(rows=rows)
    highlight = edition_entries(rows=[rows[0], rows[2]])
    return {**main, **{f"highlight/{name}": value for name, value in highlight.items()}}


def test_full_highlight_package_reports_both_editions(tmp_path):
    from showcase.agents.portable_release import verify_package

    archive = tmp_path / "portable.zip"
    write_zip(archive, highlight_package_entries())
    result = verify_package(archive)
    assert result["file_count"] == 10
    assert result["editions"]["main"]["duration_ms"] == 75000
    assert result["editions"]["main"]["simulated_shot_count"] == 1
    assert result["editions"]["highlight"]["duration_ms"] == 50000
    assert result["editions"]["highlight"]["simulated_shot_count"] == 0
