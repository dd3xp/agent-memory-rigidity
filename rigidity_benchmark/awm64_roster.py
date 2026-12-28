"""Independent, read-only census of v64 slots after a verified interruption.

The archive and history chain must first pass the original source and ledger
checks. Return aggregate diagnostics only. This module cannot authorize a run.
"""

from collections import Counter
import json
from math import isfinite
import re

from research.build_reuse import canonical, digest
from .awm64_design import ARMS, LIMITS, MODELS, allowed_slots
from .awm64_ledger import check
from .awm64_trial import heldout


LOGICAL = {"main31": 1152, "main35": 1152, "fee": 200}


def ceiling(counts, lane):
    """An unknown send consumes one assigned decision and its physical attempts."""
    check(lane in ("main31", "main35") and set(counts) == set(LOGICAL), "Lane roster")
    for k, row in counts.items():
        used = row["resolved"] + row["unresolved"]
        check(all(type(x) is int and x >= 0 for x in row.values()), "Count type")
        check(used <= row["physical"] <= LIMITS[k] and used + row["unopened"] <= LOGICAL[k],
              "Attempt or assignment overrun")
        check(row["unresolved"] == int(k == lane) and (k == lane or row["unopened"] == 0),
              "Unexpected unresolved lane")
    prior = sum(r["physical"] for r in counts.values())
    observed = counts[lane]
    logical = LOGICAL[lane] - observed["resolved"] - observed["unresolved"]
    physical = min(LIMITS[lane]-observed["physical"], sum(LIMITS.values())-prior)
    return dict(batch_physical_spent=prior, lane_physical_left=physical,
                lane_logical_left=logical, unopened=observed["unopened"],
                spare_after_one_per_unopened=physical-observed["unopened"])


def collisions(previous, future):
    """Count overlapping slots, not just distinct repeated bodies.

    An absent artifact can create two facts-only positions. Preserve both
    assignments. Never silently pool them or pick one by outcome.
    """
    previous = set(previous)
    repeats = Counter(future)
    check(all(isinstance(x, str) and re.fullmatch('[a-f0-9]{64}', x) for x in previous | set(repeats)),
          "Request identity")
    return dict(matches_prior=sum(n for key, n in repeats.items() if key in previous),
                repeats_among_new=sum(n for n in repeats.values() if n > 1),
                disjoint_singletons=sum(key not in previous and n == 1 for key, n in repeats.items()))


def _ordered(groups):
    """Derive evaluation order from the position inside a writer's assigned sequence."""
    check(len(groups) == 32 and all(len(g["sequence"]) == 32 for g in groups), "Wrong panel size")
    for offset in range(8):
        for g in groups:
            block = g["sequence"][offset*4:offset*4 + 4]
            check(sorted(r["arm"] for r in block) == sorted(ARMS) and
                  len({(r["width"], r["changed"]) for r in block}) == 1, "Mixed arm block")
            for r in block:
                yield g, r


def _physical(allowed, lane, entries, read, count, unknown):
    """Use every send intent and completion, including the response-less position."""
    slots = {s for s, meta in allowed.items() if meta["lane"] == lane}
    extracted = set()
    times = {}
    sent = {}

    def take(name):
        check(name in entries and name not in extracted, "Missing or repeated physical member")
        extracted.add(name)
        return read(name)

    for path in entries:
        if not path.startswith("attempts/") or not path.endswith(".started"):
            continue
        slot = path.split("/")[1].split(".")[0]
        check(slot in allowed, "Unassigned intent")
        if slot not in slots:
            continue
        check(slot not in sent and path == f"attempts/{slot}.attempt-1.started",
              "Only the audited one-attempt interruption is supported")
        intent = json.loads(take(path))
        claim = json.loads(take(f"requests/{slot}.json"))
        raw = take(f"requests/{slot}.body")
        attempt = json.loads(take(f"attempts/{slot}.attempt-1.json"))
        response = take(f"attempts/{slot}.attempt-1.response")
        payload = digest(raw)
        model = MODELS[lane]
        route = "/v1beta/models/"+model+":generateContent"
        identity = digest(canonical(dict(model=model, method="POST", path=route, payload_sha256=payload)))
        common = dict(slot=slot, model=model, payload_sha256=payload, request_sha256=identity)
        check(all(record.items() >= common.items() for record in (claim, attempt, intent)),
              "Unbound physical identity")
        check(claim.items() >= allowed[slot].items() and claim["path"] == route and
              attempt["ordinal"] == intent["ordinal"] == 1 and digest(response) == attempt["raw_sha256"],
              "Incorrect receipt mapping")
        if slot == unknown:
            check(attempt["network_error"] == "TimeoutError" and not response
                  and attempt["http_status"] is None, "Unknown send changed")
        else:
            take(f"results/{slot}.json")
        start = attempt["started_unix"]
        end = attempt["completed_unix"]
        check(isfinite(start) and isfinite(end) and start <= end, "Unordered timestamps")
        times[slot] = (start, end)
        sent[slot] = identity

    expected = {name for name in entries if name.split("/")[0] in ("requests", "attempts", "results")
                and name.split("/")[1].split(".")[0] in slots}
    check(extracted == expected and len(times) == count, "Unattributed or missing evidence")
    return times, sent


def audit(plan, lane, counts, partition, names, read):
    """Check a verified roster with all acquisitions and one timed-out evaluation.

    names and read refer to one authenticated, immutable archive. No request
    material, addresses, individual choices or identifiers are returned.
    """
    budget = ceiling(counts, lane)
    groups, stats = plan[lane], counts[lane]
    allowed = allowed_slots(plan)
    entries = set(names)
    check(len(entries) == len(names) and stats["histories"] == 32, "Archive census")
    block = list(_ordered(groups))
    sequence = [r["slot"] for _, r in block]
    n = stats["evaluations"]
    check(n < len(sequence) and len(sequence) == len(set(sequence)) == 1024, "Evaluation roster")
    timeout = sequence[n]
    check(partition == dict(unknown=[timeout], unopened=sequence[n+1:]) and
          stats["unopened"] == len(sequence)-n-1 and stats["resolved"] == 128+n,
          "Interruption partition drift")
    times, prior = _physical(allowed, lane, entries, read, stats["physical"], timeout)
    acquisition = [s for g in groups for s in (*g["practice"], *sorted(g["writing"].values()))]
    order = acquisition + sequence[:n+1]
    check(set(order) == set(times) and all(times[x][1] <= times[y][0] for x, y in zip(order, order[1:])),
          "Physical evidence conflicts with assigned order")
    prefix = f"suite/{lane}/"
    checkpoints = {prefix+s+".json" for s in sequence[:n]}
    frozen_path = prefix+"freeze.json"
    histories = []
    for g in groups:
        path = prefix+f"history-{g['owner']:02}.json"
        history = json.loads(read(path))
        check(history["owner"] == g["owner"], "Different historical owner")
        histories.append(history)
        checkpoints.add(path)
    check({f for f in entries if f.startswith(prefix)} == checkpoints | {frozen_path},
          "Extra or missing checkpoint")
    frozen = json.loads(read(frozen_path))
    check(frozen["histories"] == digest(canonical(histories)) and
          set(frozen["requests"]) == set(sequence), "Historical commitment or scope changed")
    by_owner = {x["owner"]: x for x in histories}
    check(len(by_owner) == 32, "Repeated history")
    future = []
    for i, (g, item) in enumerate(block):
        req, _ = heldout(g, by_owner[g["owner"]], item, MODELS[lane])
        check(req.sha256 == frozen["requests"][req.slot], "New task differs from frozen input")
        if i <= n:
            check(prior[req.slot] == req.sha256, "Observed task differs")
        else:
            check(req.slot not in prior, "Previously opened slot")
            future.append(req.sha256)
    overlap = collisions(prior.values(), future)
    return dict(dispatched=False, budget=budget, content=overlap, verified_prefix=n,
                unknown=1, counts_even_if_unanswered=True,
                unknown_content_matches=future.count(prior[timeout]),
                changed_multi_unopened=sum(int(r["changed"] and r["width"] > 1)
                                           for _, r in block[n+1:]))
