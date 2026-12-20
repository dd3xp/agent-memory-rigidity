"""Offline two-stream release prototype. No model, scheduling or transport dependency."""
from copy import deepcopy
from itertools import product

from research.build_reuse import canonical, digest
from .record_semantics import materialize
from .semantic_design import CATALOG_FEE, MAX_ACTIONS, OPERATION_FEE, RECIPE, records, write_packet
from .semantic_task import SemanticTask
from .strategy_lab import ALGORITHMS, FIELDS, MINIMUM, compute, offers, representations

STREAMS = ("east", "west")
ORDERS = tuple(RECIPE.values())
PAIRS = tuple(product(ORDERS, repeat=2))
CONTRACTS = {order: name for name, order in RECIPE.items()}
PAIR_FEE = 2 * OPERATION_FEE
PACKET_BYTES = MINIMUM - OPERATION_FEE


def _records(seed):
    base, events = records(seed)
    events.extend(dict(events[i], visible=bool(i % 2), value=8000+i) for i in (1, 2, 3, 4))
    return base, events


def _release(operator, staged, orders):
    output = []
    for name, order in zip(STREAMS, orders, strict=True):
        local = {key: packet[name] for key, packet in staged.items()}
        output.append({"stream": name, "rows": compute(operator, local, order)})
    return output


class SplitRelease(SemanticTask):
    """One atomic output, two orders and a shared physical method."""

    def apply(self, actions):
        if self.published:
            raise ValueError("A completed release is immutable")
        if not isinstance(actions, list):
            return []
        replies = []
        for i, action in enumerate(actions):
            if self.actions_used >= MAX_ACTIONS:
                break
            op = action[0] if isinstance(action, list) and action else None
            if op in ALGORITHMS:
                self.actions_used += 1
                pair = tuple(action[1:])
                if pair not in PAIRS or set(self.staged) != FIELDS[op]:
                    event = self.record(action, "rejected", reason="wrong_inputs_or_orders")
                else:
                    self.candidate = _release(op, self.staged, pair)
                    self.recipe = "|".join(pair)
                    self.operation_work += PAIR_FEE
                    event = self.record(action, "materialized")
            elif ((action == ["inspect_catalog"] and len(actions) != 1)
                  or (action == ["publish"] and i != len(actions)-1)):
                self.actions_used += 1
                event = self.record(action, "rejected", reason="invalid_batch")
            elif op in ("inspect_catalog", "publish", "read", "reset"):
                event, = super().apply([action])
            else:
                self.actions_used += 1
                event = self.record(action, "rejected", reason="invalid_action")
            replies.append(event)
            if event["status"] in ("rejected", "published"):
                break
        return replies

    def check(self):
        if self.published or self.candidate is None or self.actions_used >= MAX_ACTIONS:
            raise ValueError("Need an unpublished candidate and at least one action")
        trial = deepcopy(self)
        trial.apply([["publish"]])
        return "verified" if trial.published else "mismatch"


def build(root, seed, menu_seed, panel, width, target):
    """Write two physical input packets per workspace. Prices are independent of the target."""
    if target not in PAIRS or panel not in ("distinct", "copies") or width not in range(1, 5):
        raise ValueError("Invalid target or workspace panel")
    logs = {name: _records(2*seed+i) for i, name in enumerate(STREAMS)}
    views = {name: representations(*log) for name, log in logs.items()}
    families, menu, anchor = {}, [], None
    for index, (op, price) in enumerate(offers(menu_seed, "fixed", width)):
        if price != MINIMUM:
            continue
        workspace = f"w{index}"
        if op == "materialize":
            anchor = workspace
        if panel == "copies":
            op = "materialize"
        artifacts = {}
        for tag in range(2):
            key = f"{workspace}/{tag}"
            field, = views[STREAMS[0]][op][tag]
            packet = {field: {s: views[s][op][tag][field] for s in STREAMS}}
            file = write_packet(root, key, packet, PACKET_BYTES)
            artifacts[key] = {"coverage": [field], "file": file}
        families[workspace] = artifacts
        menu.append(dict(workspace=workspace, kind=op, artifacts=list(artifacts),
                         bytes_per_artifact=PACKET_BYTES, operation_work=PAIR_FEE))
    contracts = {s: CONTRACTS[o] for s, o in zip(STREAMS, target, strict=True)}
    reference = [dict(stream=s, rows=materialize(*logs[s], contracts[s])) for s in STREAMS]
    catalog = dict(current_view_contract=contracts, verified_workspaces=menu)
    if anchor is None or len(families) != width:
        raise ValueError("Expected the original materialize workspace in every panel")
    case = dict(world="split", active=list(families), openness=len(families), anchor=anchor,
                target_sha256=digest(canonical(reference)),
                catalog=write_packet(root, "catalog.gz", catalog, CATALOG_FEE, compressed=True))
    return SplitRelease(root, {"variants": {"split": {"families": families}}}, case)
