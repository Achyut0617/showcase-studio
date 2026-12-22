from hashlib import sha256

from showcase.agents.preview_bundle import PREVIEW_ARTIFACTS, inventory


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
