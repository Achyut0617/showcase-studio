"""Voice capture: help anyone record clean voice samples for their voice clone.

Works for a person with a phone in a noisy room as well as one with a studio mic:

script  -> what to read: a consent line first, then lines that cover the sounds,
           words and moods the clone needs (English, plus Marathi/Hindi starter sets)
quality -> listens to each take and says in plain words if it is good, usable or
           needs a re-take (noise, too loud, too quiet, too short, wrong format)
clean   -> removes steady background noise with DeepFilterNet when it is installed,
           then checks the result again
session -> one folder per recording session: script, consent record, quality report

Recordings stay on the user's machine (``voice-samples/`` is git-ignored).
"""

from showcase.voice_capture.quality import QualityReport, check_file
from showcase.voice_capture.script import Line, build_script
from showcase.voice_capture.session import new_session

__all__ = ["Line", "QualityReport", "build_script", "check_file", "new_session"]
