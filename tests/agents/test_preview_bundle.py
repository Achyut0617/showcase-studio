import json
from hashlib import sha256

import pytest

from showcase.agents.preview_bundle import PREVIEW_ARTIFACTS, inventory, verify_preview


def test_inventory_contains_only_expected_files(tmp_path):
    for name in PREVIEW_ARTIFACTS:
        (tmp_path / name).write_bytes(name.encode())
    (tmp_path / "unrelated.txt").write_text("ignored")
    details = inventory(tmp_path)
    assert set(details) == set(PREVIEW_ARTIFACTS)
    assert details["showcase.srt"] == {
        "bytes": len("showcase.srt"),
        "sha256": sha256(b"showcase.srt").hexdigest(),
    }



def _bundle(folder):
    for name in PREVIEW_ARTIFACTS:
        (folder / name).write_bytes(b"original")
    report = {"schema_version": 1, "artifacts": inventory(folder)}
    (folder / "review.json").write_text(json.dumps(report), encoding="utf-8")
    return report["artifacts"]


def test_verify_detects_same_size_edits(tmp_path):
    expected = _bundle(tmp_path)
    assert verify_preview(tmp_path) == expected
    (tmp_path / "showcase.srt").write_bytes(b"modified")
    with pytest.raises(ValueError, match="showcase.srt"):
        verify_preview(tmp_path)


def test_verify_rejects_missing_files(tmp_path):
    _bundle(tmp_path)
    (tmp_path / "showcase.vtt").unlink()
    with pytest.raises(ValueError, match="Cannot read showcase.vtt"):
        verify_preview(tmp_path)



def test_verify_command_detects_edited_preview(tmp_path, capsys):
    from showcase.cli import main

    _bundle(tmp_path)
    assert main(["verify-preview", str(tmp_path)]) == 0
    assert "preview verified: 3 files" in capsys.readouterr().out
    (tmp_path / "showcase.mp4").write_bytes(b"not the same")
    assert main(["verify-preview", str(tmp_path)]) == 2
    assert "showcase.mp4" in capsys.readouterr().err


@pytest.mark.parametrize("entry", [
    None, {"bytes": True, "sha256": "a" * 64},
    {"bytes": -1, "sha256": "a" * 64},
    {"bytes": 8, "sha256": "not-a-hash"},
])
def test_verify_rejects_invalid_artifact_metadata(tmp_path, entry):
    _bundle(tmp_path)
    path = tmp_path / "review.json"
    report = json.loads(path.read_text())
    report["artifacts"]["showcase.mp4"] = entry
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="Invalid artifact metadata for showcase.mp4"):
        verify_preview(tmp_path)


def test_verify_refuses_artifact_symlinks(tmp_path):
    _bundle(tmp_path)
    other = tmp_path / "other"
    other.write_bytes(b"original")
    artifact = tmp_path / "showcase.mp4"
    artifact.unlink()
    try:
        artifact.symlink_to(other)
    except OSError:
        pytest.skip("symlinks not supported")
    with pytest.raises(ValueError, match="Cannot read showcase.mp4"):
        verify_preview(tmp_path)


def test_verify_rejects_duplicate_report_keys(tmp_path):
    _bundle(tmp_path)
    path = tmp_path / "review.json"
    path.write_text('{"schema_version": 1, "schema_version": 1}')
    with pytest.raises(ValueError, match="Duplicate review key"):
        verify_preview(tmp_path)


def test_verify_rejects_boolean_schema_version(tmp_path):
    _bundle(tmp_path)
    path = tmp_path / "review.json"
    path.write_text('{"schema_version": true}')
    with pytest.raises(ValueError, match="unsupported"):
        verify_preview(tmp_path)



def test_parse_review_accepts_text_without_a_job():
    from showcase.agents.preview_bundle import parse_review

    assert parse_review('{"schema_version": 1}') == {"schema_version": 1}
    with pytest.raises(ValueError, match="Duplicate"):
        parse_review('{"schema_version": 1, "schema_version": 1}')



def test_validate_inventory_without_files():
    from showcase.agents.preview_bundle import PREVIEW_ARTIFACTS, validated_inventory

    data = {name: {"bytes": 3, "sha256": "a" * 64} for name in PREVIEW_ARTIFACTS}
    assert validated_inventory({"artifacts": data}) == data
    data["showcase.mp4"]["bytes"] = True
    with pytest.raises(ValueError, match="Invalid artifact metadata"):
        validated_inventory({"artifacts": data})
