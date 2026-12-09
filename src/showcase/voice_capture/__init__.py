"""Voice capture: help anyone record clean voice samples for their voice clone.

Works for a person with a phone in a noisy room as well as one with a studio mic.
Recordings stay on the user's machine (``voice-samples/`` is git-ignored).
"""

from showcase.voice_capture.quality import QualityReport, check_file
from showcase.voice_capture.script import Line, build_script

__all__ = ["Line", "QualityReport", "build_script", "check_file"]
