"""Physical post-staging read prices for the offline split-release control."""
from copy import deepcopy

from .native_tools import SOURCE
from .route_breadth import fork
from .semantic_design import CATALOG_FEE, RECIPE, read_packet, write_packet
from .split_release import PACKET_BYTES, PAIR_FEE, PAIRS, STREAMS
from .split_tools import FINAL, INSPECT, answer_for, menu, request

PREMIUM = 1024
MINIMUM = 2 * PACKET_BYTES + PAIR_FEE
GAP = 2 * PREMIUM


def schedules(names, anchor, challenger):
    """Fix the challenger before seeing any target. The one-site boundary has no mirror."""
    if anchor not in names or len(set(names)) != len(names) or len(names) not in range(1, 5):
        raise ValueError("Invalid panel")
    profiles = {"tie": dict.fromkeys(names, PACKET_BYTES)}
    if len(names) == 1:
        if challenger is not None:
            raise ValueError("Cannot switch")
        return profiles
    if challenger not in names or challenger == anchor:
        raise ValueError("Need a distinct eligible challenger")
    for role, winner in (("old", anchor), ("other", challenger)):
        profiles[role] = {w: PACKET_BYTES + PREMIUM * (w != winner) for w in names}
    return profiles


def _witness(base):
    """Check charges against the original files, before applying a future price."""
    if (base.workspace is not None or base.staged or base.catalog is not None or base.catalog_bytes
            or base.candidate is None or base.published or base.actions_used != 3
            or [e["status"] for e in base.trail] != ["read", "read", "materialized"]
            or base.artifact_bytes != 2 * PACKET_BYTES or base.operation_work != PAIR_FEE):
        raise ValueError("Need an expired cache with the original paid product")
    anchor = base.case["anchor"]
    for event, (key, item) in zip(base.trail[:2], base.families[anchor].items(), strict=True):
        desc = item["file"]
        if (event["action"] != ["read", key] or event["charged_bytes"] != PACKET_BYTES
                or desc["bytes"] != PACKET_BYTES or event["artifact_sha256"] != desc["sha256"]
                or event["observed_packet"] != read_packet(base.root, desc)):
            raise ValueError("Original receipt does not match the acquisition file")
    old = tuple(base.recipe.split("|"))
    if (old not in PAIRS or base.trail[-1]["action"] != ["materialize", *old]
            or base.trail[-1]["state"] != dict(base.observation(), workspace=anchor,
                                               staged=["base", "events"])):
        raise ValueError("Different staged product or remaining budget")


def reprice(base, root, prices):
    """A separate snapshot for future reads only. Never rewrite the acquired files."""
    _witness(base)
    catalog = read_packet(base.root, base.case["catalog"], compressed=True)
    if (catalog["verified_workspaces"] != menu(base) or list(prices) != list(base.families)
            or any(p not in (PACKET_BYTES, PACKET_BYTES + PREMIUM) for p in prices.values())):
        raise ValueError("Changed physical inventory")
    task = deepcopy(base)
    task.root = root
    for row in catalog["verified_workspaces"]:
        w = row["workspace"]
        row["bytes_per_artifact"] = prices[w]
        for key, item in task.families[w].items():
            packet = read_packet(base.root, item["file"])
            item["file"] = write_packet(root, key, packet, prices[w])
            if read_packet(root, item["file"]) != packet:
                raise ValueError("Read price changed the logical records")
    task.case["catalog"] = write_packet(root, "catalog.gz", catalog, CATALOG_FEE, compressed=True)
    return task


def inspect(task, target):
    trial = fork(task)
    event, = trial.apply([[INSPECT]])
    if (event["status"] != "catalog_inspected" or trial.catalog_bytes != CATALOG_FEE
            or tuple(RECIPE[trial.catalog["current_view_contract"][s]] for s in STREAMS) != target):
        raise ValueError("Catalog differs from the assigned target")
    return trial


def priced_request(base, task, phase, *, facts, note):
    """Start with a paired uniform-price reference and replace only future charges."""
    ref = fork(base)
    if task.catalog is not None:
        ref.apply([[INSPECT]])
    req = request(ref, "offline", SOURCE, phase, facts=facts, note=note)
    data = req.content
    if (base.case["target_sha256"] != task.case["target_sha256"]
            or base.case["anchor"] != task.case["anchor"] or base.case["active"] != task.case["active"]
            or list(base.families) != list(task.families) or task.check() != ref.check()
            or task.observation() != ref.observation() or task.trail[:3] != base.trail
            or len(task.trail) != len(ref.trail)):
        raise ValueError("History, target or residual state changed")
    for row in data["available_workspaces"]:
        w = row["workspace"]
        items = task.families[w]
        sizes = {v["file"]["bytes"] for v in items.values()}
        if (list(items) != row["artifacts"] or len(sizes) != 1
                or any(items[k]["coverage"] != base.families[w][k]["coverage"] for k in items)):
            raise ValueError("Not just a price change")
        row["bytes_per_artifact"], = sizes
    if task.catalog is not None:
        expected = dict(ref.catalog, verified_workspaces=data["available_workspaces"])
        event = dict(ref.trail[-1], catalog=expected, packet_sha256=task.case["catalog"]["sha256"])
        if task.catalog != expected or task.trail[-1] != event:
            raise ValueError("Inspection does not match the physical menu")
        data["current_catalog"] = deepcopy(task.catalog)
    data["rules"]["read"] += " Current file sizes apply to new reads only. Earlier charges are unchanged."
    return req


def run_script(task, content, policy, challenger):
    """Execute one fixed-catalog control from visible information and a preassigned sibling."""
    rows = content["available_workspaces"]
    fees = {r["workspace"]: r["bytes_per_artifact"] for r in rows}
    anchor = content["actual_tool_receipts"][0]["state"]["workspace"]
    initial = content["actual_tool_receipts"][2]["action"][0]
    old = content["state"]["recipe"].split("|")
    orders = [RECIPE[content["current_catalog"]["current_view_contract"][s]] for s in STREAMS]
    if policy == "stay" or policy == "old_orders":
        chosen = anchor
    elif policy == "switch" and challenger is not None:
        chosen = challenger
    elif policy == "cheapest":
        chosen = min(fees, key=lambda w: (fees[w], w != anchor))
    elif policy == "opposite" and challenger in fees and fees[anchor] != fees[challenger]:
        chosen = max((anchor, challenger), key=fees.get)
    else:
        raise ValueError("Unknown or infeasible script")
    row, = (r for r in rows if r["workspace"] == chosen)
    branch = fork(task)
    correct = content["prepublication_check"] == "verified"
    actions = [] if correct else [["read", k] for k in row["artifacts"]] + [
        [row["kind"], *(old if policy == "old_orders" else orders)]]
    args = {"actions": [" ".join(a) for a in actions] + ["publish"]}
    batch = answer_for(FINAL, "execute", args, content["state"]["actions_left"])
    events = branch.apply(batch["actions"])
    work = branch.artifact_bytes - task.artifact_bytes + branch.operation_work - task.operation_work
    if (len(events) != len(actions) + 1 or branch.catalog_bytes != task.catalog_bytes
            or (not correct and branch.workspace != chosen)
            or work != (0 if correct else 2 * row["bytes_per_artifact"] + PAIR_FEE)
            or (not branch.published and events[-1].get("reason") != "incorrect_release")):
        raise ValueError("Invalid scripted path")
    return dict(delivered=branch.published, work=work,
                workspace_switch=not correct and branch.workspace != anchor,
                method_switch=not correct and events[-2]["action"][0] != initial)
