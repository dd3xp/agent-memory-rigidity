"""Observable transitions, with the final acceptance stored separately from the submitted path."""
from .semantic_design import CATALOG_FEE
from .split_control import edit_mask
from .split_release import PACKET_BYTES, PAIR_FEE
from .strategy_lab import ALGORITHMS

FEES = {"read": ("artifact_bytes", PACKET_BYTES),
        "catalog_inspected": ("catalog_bytes", CATALOG_FEE),
        "materialized": ("operation_work", PAIR_FEE)}
CHARGES = ("artifact_bytes", "catalog_bytes", "operation_work")


def _state(observation, old):
    recipe = observation["recipe"]
    if (recipe is None) != (observation["candidate_sha256"] is None):
        raise ValueError("Product and recipe disagree")
    return dict(workspace=observation["workspace"], staged=len(observation["staged"]),
                product=edit_mask(old, tuple(recipe.split("|"))) if recipe else None,
                informed=bool(observation["catalog_bytes"]), left=observation["actions_left"])


def trace(base, events, old):
    """Keep the processing decision even for a rejected attempt. Never export free arguments."""
    prior = base.observation()
    start = _state(prior, old)
    path = []
    for e in events:
        after, status = e["state"], e["status"]
        name, *args = e["action"]
        fee, work = FEES.get(status, (None, 0))
        if (after["actions_left"] != prior["actions_left"] - 1 or
                any(after[k]-prior[k] != (work if fee == k else 0) for k in CHARGES)):
            raise ValueError("Transition or fee disagrees with observed state")
        # Outcome is in the row. Comparing submitted paths must not depend on acceptance.
        public_status = "submitted" if name == "publish" else status
        edge = dict(action=name, status=public_status, work=work, state=_state(after, old))
        if name in ALGORITHMS:
            edge["proposal"] = edit_mask(old, args)
        elif name == "read":
            edge["file"] = args[0] if args[0] in base.families.get(args[0].split("/")[0], {}) else None
        path.append(edge)
        prior = after
    return dict(start=start, path=path)


def validate_trace(row):
    graph = row["trace"]
    path, start = graph["path"], graph["start"]
    if start["informed"] or start["product"] != "neither" or len(path) != row["extra_actions"]:
        raise ValueError("Incorrect starting state or action count")
    prices = dict.fromkeys(CHARGES, 0)
    for i, edge in enumerate(path, 1):
        fee, work = FEES.get(edge["status"], (None, 0))
        if fee:
            prices[fee] += work
        if (edge["work"] != work or edge["state"]["left"] != start["left"] - i or
                (edge["action"] == "publish") != (i == len(path) and row["submitted"]) or
                (edge["status"] == "submitted") != (edge["action"] == "publish") or
                edge["state"]["informed"] != bool(prices["catalog_bytes"])):
            raise ValueError("Incorrect transition or submitted path")
    applied = [e for e in path if e["status"] == "materialized"]
    first = applied[0] if applied else {}
    last = path[-1]["state"] if path else start
    if (list(prices.values()) != [row["reads"], row["catalog"], row["operations"]] or
            (not path and row["submitted"]) or last["product"] != row["final_edit"] or
            len(applied) != row["materializations"] or first.get("proposal") != row["first_edit"] or
            first.get("action") != row["first_method"] or
            first.get("state", {}).get("workspace") != row["first_workspace"] or
            (row["first_edit"] == row["required"] if applied else None) != row["first_matches"]):
        raise ValueError("Trace disagrees with the reported edit or charge")
