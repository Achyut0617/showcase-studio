from types import SimpleNamespace

import pytest

from showcase.agents import export


def test_silent_mode_does_not_require_speech_tool(monkeypatch):
    job = SimpleNamespace(status_of=lambda stage: "done")
    monkeypatch.setattr(export.shutil, "which", lambda name: name if name != "espeak-ng" else None)
    export.preview_prerequisites(job, silent=True)
    with pytest.raises(ValueError, match="espeak-ng"):
        export.preview_prerequisites(job, silent=False)
