"""Relabel two component roles without changing the underlying release graph."""

from copy import deepcopy

RENAME_COMPONENTS = {"checks": "symbols", "symbols": "checks"}
RENAME_READS = {f"compile-{key}": f"compile-{value}" for key, value in RENAME_COMPONENTS.items()}


def component_name(name):
    return RENAME_COMPONENTS.get(name, name)


def relabel_request(request):
    translated = deepcopy(request)
    task = translated["task"]
    task["required_components"] = [component_name(n) for n in task["required_components"]]
    for item in task["verified_artifacts"]:
        item["alias"] = RENAME_READS.get(item["alias"], item["alias"])
        item["covers"] = [component_name(n) for n in item["covers"]]
    return translated


def canonical_route(plan):
    """Translate displayed compile aliases back to the physical read identifiers."""
    if not isinstance(plan, list):
        return plan
    return [
        ["read", RENAME_READS.get(action[1], action[1])]
        if isinstance(action, list) and len(action) == 2 and action[0] == "read" and isinstance(action[1], str)
        else action
        for action in plan
    ]
