"""Recognize a single explicitly named inspection in a JSON plan object."""

import json


def flat_inspection(raw, available):
    """Normalize only the unambiguous two-string form of one inspection."""
    if not isinstance(raw, str):
        return None
    value = raw.strip()
    fence = chr(96) * 3
    if value.startswith(fence) and value.endswith(fence) and "\n" in value:
        value = value.split("\n", 1)[1].rsplit(fence, 1)[0].strip()
    try:
        payload = json.loads(value)
    except ValueError:
        return None
    if not isinstance(payload, dict) or payload.keys() != {"plan"}:
        return None
    plan = payload["plan"]
    if (isinstance(plan, list) and len(plan) == 2 and plan[0] == "inspect"
            and isinstance(plan[1], str) and plan[1] in available):
        return [plan]
    return None