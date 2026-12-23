"""Review a verified local preview without loading the original job."""

from pathlib import Path

from showcase.agents.preview_bundle import load_review, verify_inventory


def read_preview(folder: Path) -> dict:
    """Load and verify the exact same report snapshot."""
    report = load_review(folder)
    verify_inventory(folder, report)
    return report
