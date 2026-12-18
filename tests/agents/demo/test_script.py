import json

import pytest

from showcase.agents.demo.script import SCRIPT_VERSION, Chapter, DemoScript, Shot


def test_shot_drops_empty_fields():
    shot = Shot("code", "the CLI entry point", path="app/cli.py", seconds=6)
    assert shot.to_dict() == {"kind": "code", "what": "the CLI entry point",
                              "path": "app/cli.py", "simulated": False, "seconds": 6}


def test_unknown_shot_kind_is_refused():
    with pytest.raises(ValueError, match="shot kind"):
        Shot("browser", "a web page")


def test_chapter_and_script_add_up_seconds():
    ch = Chapter("intro", "What it is", "say what it does", 1, "brief.json",
                 [Shot("title", "name", seconds=4), Shot("title", "problem", seconds=5.5)])
    script = DemoScript("NearbyConnect", simulated=False, simulated_reason=None, chapters=[ch])
    assert ch.seconds == 9.5 and script.total_seconds == 9.5
    data = script.to_dict()
    assert data["version"] == SCRIPT_VERSION and data["chapters"][0]["seconds"] == 9.5
    json.dumps(data)  # plain JSON all the way down
