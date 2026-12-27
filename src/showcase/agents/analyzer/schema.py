"""JSON Schema for providers that support structured generation."""

import json

from showcase.agents.analyzer.brief import SCHEMA


def _shape(example: dict | list | str) -> dict:
    """Follow the same required fields and array item shapes as the prompt."""
    if isinstance(example, dict):
        return {
            "type": "object",
            "properties": {key: _shape(value) for key, value in example.items()},
            "required": list(example),
            "additionalProperties": False,
        }
    if isinstance(example, list):
        return {"type": "array", "items": _shape(example[0])}
    return {"type": "string"}


BRIEF_SCHEMA = _shape(json.loads(SCHEMA))
