"""Review a verified local preview without loading the original job."""

from pathlib import Path

from showcase.agents.preview_bundle import load_review, verify_inventory


def read_preview(folder: Path) -> dict:
    """Load and verify the exact same report snapshot."""
    report = load_review(folder)
    verify_inventory(folder, report)
    return report


def review_shots(report: dict) -> list[dict]:
    """Return display-safe shot metadata, rejecting incomplete reports."""
    shots = report.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ValueError("Preview report has no shots")
    result = []
    for number, shot in enumerate(shots, 1):
        if (not isinstance(shot, dict)
                or any(not isinstance(shot.get(key), str) or not shot[key].strip()
                       for key in ("chapter", "kind", "text"))
                or any(type(shot.get(key)) is not bool for key in ("simulated", "missing"))
                or shot["missing"]):
            raise ValueError(f"Invalid or missing shot metadata at shot {number}")
        result.append({key: shot[key] for key in (
            "chapter", "kind", "text", "seconds", "simulated",
        ) if key in shot})
    return result
