"""Public finite v20 trajectories, paired scores and charges. No model adapter."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from pathlib import Path
import re

from .acquisition_design import ARMS, FIRST_RECIPES, INSPECTIONS, SOURCE, STUDY, check_plan
from .acquisition_graph import encode, trace
from .acquisition_score import score
from .analysis import usage_summary
from .native_tools import _native_calls
from .runner import load, save
from .split_tools import INSPECT, SKIP

FIELDS = {"input_tokens", "output_tokens", "reasoning_tokens"}
RETRY = {"http_429", "http_500", "http_502", "http_503", "http_504",
         "incomplete_native_json", "incomplete_network_read"}
MODEL_STATUS = {None: "completed", "invalid_response": "completed", "model_invalid_tool": "invalid_tool",
                "model_blocked": "blocked", "model_output_limit": "output_limit"}


def invalid_reason(raw):
    """Distinguish explicit structured lookup actions, ignoring generated prose entirely."""
    try:
        calls, _ = _native_calls("google", raw)
    except (KeyError, TypeError, ValueError, IndexError, AttributeError):
        return "invalid_tool"
    for call in calls:
        if not isinstance(call, dict):
            continue
        if call.get("name") in (INSPECT, SKIP):
            return "lookup_in_final"
        args = call.get("args")
        if call.get("name") != "execute" or not isinstance(args, dict):
            continue
        items = args.get("actions")
        if isinstance(items, list) and any(
                isinstance(x, str) and x.split()[:1] in ([INSPECT], [SKIP]) for x in items):
            return "lookup_in_final"
    return "invalid_tool"


def project(layout, private, audit, raw_for_slot):
    """Pass only finite primitives and counts through this one-way boundary."""
    check_plan(layout)
    if private["study"] != STUDY:
        raise ValueError("Wrong source")
    actions, ledger = [], []
    for item, row, call in zip(layout["schedule"], private["rows"], audit, strict=True):
        slot = item["slot"]
        if (any(row[k] != v for k, v in item.items()) or call["slot"] != slot
                or call["model"] != SOURCE or call["status"] != MODEL_STATUS[row["failure"]]):
            raise ValueError("Wrong assignment or response")
        failure = row["failure"]
        rejection = {"model_blocked": "refusal", "model_output_limit": "output_limit"}.get(failure)
        if failure and not rejection:
            rejection = invalid_reason(raw_for_slot(slot))
        batch = encode(item["owner"], item["episode"], row["commands"] or [])
        decision = dict(slot=slot, batch=batch, rejection=rejection)
        if trace(item, decision)["outcome"] != row["outcome"]:
            raise ValueError("The finite graph and physical execution disagree")
        actions.append(decision)
        attempts = [{k: a[k] for k in ("receipt_sha256", "status", "usage")} for a in call["physical_attempts"]]
        ledger.append(dict(slot=slot, model=SOURCE, status=call["status"],
                           reported_effort=call["reported_effort"], physical_attempts=attempts))
    reconstruct(layout, actions, ledger)
    return actions, ledger


def _check_cost(call, decision, hashes):
    attempts = call["physical_attempts"]
    if (set(call) != {"slot", "model", "status", "reported_effort", "physical_attempts"} or not attempts
            or call["slot"] != decision["slot"] or call["model"] != SOURCE
            or call["reported_effort"] not in (None, "high")):
        raise ValueError("Unknown or missing decision charge")
    for n, attempt in enumerate(attempts, 1):
        key, usage = attempt["receipt_sha256"], attempt["usage"]
        if (set(attempt) != {"receipt_sha256", "status", "usage"} or key in hashes
                or not re.fullmatch("[0-9a-f]{64}", key) or set(usage) != FIELDS
                or any(v is not None and (type(v) is not int or v < 0) for v in usage.values())):
            raise ValueError("Unknown or repeated physical receipt")
        hashes.add(key)
        if n < len(attempts):
            if attempt["status"] not in RETRY:
                raise ValueError("Unregistered retry")
            continue
        status = call["status"]
        permitted = {None: {"completed"}, "refusal": {"blocked"}, "output_limit": {"output_limit"},
                     "invalid_tool": {"completed", "invalid_tool"},
                     "lookup_in_final": {"completed", "invalid_tool"}}
        if attempt["status"] != status or status not in permitted[decision["rejection"]]:
            raise ValueError("Charge and tool status disagree")


def prior(item):
    if item["episode"] == 1:
        return "none"
    owner = item["owner"]
    if INSPECTIONS[owner-1][0]:
        return "earlier_catalog"
    if owner in FIRST_RECIPES:
        # The only non-inspecting first episode with a computation is H5, a publication.
        if owner != 5:
            raise ValueError("Unknown prior support")
        return "earlier_delivery"
    return "earlier_reads"


def reconstruct(layout, actions, ledger):
    check_plan(layout)
    rows, paths, hashes = [], {}, set()
    for i, (item, decision, call) in enumerate(zip(layout["schedule"], actions, ledger, strict=True)):
        path = trace(item, decision)
        _check_cost(call, decision, hashes)
        slot = item["slot"]
        paths[slot] = path
        out = path["outcome"]
        steps = path["path"]
        computed = [e["product"] for e in steps if e["status"] == "materialized"]
        terminal = decision["rejection"] or out["terminal"]
        rows.append(dict(**item, position=i % 4 + 1, prior=prior(item), terminal=terminal,
                         valid=decision["rejection"] is None, read_both=any(e["files"] == 2 for e in steps),
                         computed=bool(computed), first_right=bool(computed and computed[0] == path["goal"]),
                         submitted=any(e["command"] == "publish" for e in steps),
                         delivered=out["delivered"], actions=len(steps), unexecuted=path["unexecuted"],
                         lookup_work=out["lookup_work"], work=out["incremental_work"],
                         excess=path["excess"], efficient=path["excess"] == 0))
    return rows, paths


def counts(rows):
    result = dict(n=len(rows), terminal=dict(Counter(r["terminal"] for r in rows)))
    for key in ("valid", "read_both", "computed", "first_right", "submitted", "delivered",
                "actions", "unexecuted", "lookup_work", "work", "efficient"):
        result[key] = sum(r[key] for r in rows)
    result["failed_work"] = sum(r["work"] for r in rows if not r["delivered"])
    result["delivered_excess"] = sum(r["excess"] for r in rows if r["delivered"])
    return result


def grouped(rows):
    groups = defaultdict(list)
    for row in rows:
        for key in ("owner", "inspected", "episode", "position", "prior"):
            groups[f"{key}_{row[key]}"].append(row)
        groups["all"].append(row)
    return {k: {arm: counts([r for r in v if r["arm"] == arm]) for arm in ARMS}
            for k, v in sorted(groups.items())}


def comparisons(layout, rows):
    result = score(layout, {r["slot"]:r["delivered"] for r in rows})
    cells = defaultdict(dict)
    for r in rows:
        cells[r["owner"], r["episode"]][r["arm"]] = r
    totals = {}
    for a, b in (("both", "legacy"), ("phase", "legacy"), ("both", "boundary"),
                 ("boundary", "legacy"), ("both", "phase")):
        pairs = Counter((r[b]["terminal"], r[a]["terminal"]) for r in cells.values())
        totals[f"{a}_minus_{b}"] = dict(
            gain=sum(r[a]["delivered"] and not r[b]["delivered"] for r in cells.values()),
            loss=sum(r[b]["delivered"] and not r[a]["delivered"] for r in cells.values()),
            net=sum(r[a]["delivered"]-r[b]["delivered"] for r in cells.values()),
            transitions=[dict(before=x, after=y, count=v) for (x,y),v in sorted(pairs.items())])
    owners = Counter()
    for (h, _), r in cells.items():
        owners[h] += r["both"]["delivered"]-r["legacy"]["delivered"]
    total = result["registered"]["net_both_minus_legacy"]
    result["owners"] = {str(h): dict(net=delta, excluding=total-delta) for h,delta in sorted(owners.items())}
    result["paired"] = totals
    return result


def cost(rows, ledger):
    groups = defaultdict(list)
    for row, c in zip(rows, ledger, strict=True):
        groups["all"].append(c)
        groups[row["arm"]].append(c)
    return {k: dict(**usage_summary(cs)[SOURCE],
                    echoed_high=sum(c["reported_effort"] == "high" for c in cs),
                    retried_decisions=sum(len(c["physical_attempts"]) > 1 for c in cs))
            for k, cs in groups.items()}


def derive(source, output):
    layout, actions, ledger = [load(source/f) for f in ("plan.json", "actions.json", "model-decisions.json")]
    rows, paths = reconstruct(layout, actions, ledger)
    scores = comparisons(layout, rows)
    save(output/"scores.json", scores)
    save(output/"strata.json", grouped(rows))
    save(output/"paths.json", paths)
    save(output/"costs.json", cost(rows, ledger))
    with (output/"decisions.csv").open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return scores["registered"]


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(derive(args.source, args.output))
