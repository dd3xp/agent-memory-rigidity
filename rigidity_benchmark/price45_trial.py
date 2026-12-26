"""Direct replication binding. The three control functions are locked to the pilot.

Keep the pilot sources immutable. Parity tests require identical function bodies
for execution, scoring and synthetic replay. Only the bound design changes.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock

from research.build_reuse import canonical, digest
from .cross_model import save_same
from .price44_check import scripted
from .price44_score import verify
from .price44_trial import acquire, decide, freeze
from .price45_design import (
    BODY_BOUND, CAP, SOURCE, STUDY, allowed_slots, anchor, blocks, ledger, optimize,
)
from .rollup43_score import exact


def execute(folder, plan, adapter, *, workers=1):
    if type(workers) is not int or workers not in (1, 2):
        raise ValueError("At most two workers")
    allowed, pool = allowed_slots(plan), blocks()
    paused, lock, seen = Event(), Lock(), set()

    def guarded(req):
        with lock:
            if paused.is_set() or req.slot not in allowed or req.slot in seen or req.model != SOURCE:
                raise ValueError("Unexpected or repeated slot")
            seen.add(req.slot)
        try:
            expected = req.sha256
            if len(req.wire_bytes()) > BODY_BOUND:
                raise ValueError("Oversized call")
            reply = adapter(req)
            if req.sha256 != expected or not reply.attempts or not reply.response_id:
                raise ValueError("Unbound outcome")
            return reply
        except BaseException:
            paused.set()
            raise

    def run(function, items):
        def stopped_on_error(item):
            try:
                return function(item)
            except BaseException:
                paused.set()
                raise
        with ThreadPoolExecutor(max_workers=workers) as executor:
            return list(executor.map(stopped_on_error, items))

    def learn(g):
        history, calls = acquire(g, pool[g["owner"]-1], guarded)
        save_same(folder / f"history-{g['owner']}.json", history)
        return history, calls

    learned = run(learn, plan["schedule"])
    histories = [h for h, _ in learned]
    requests, pin = freeze(plan, pool, histories)
    save_same(folder/"locked.json", pin)

    def evaluate(g):
        rows, calls = [], []
        for x in g["sequence"]:
            req = requests[x["slot"]]
            if req.sha256 != pin["hashes"][req.slot]:
                raise ValueError("Locked decision changed")
            action = decide(guarded, req, calls)
            record = dict(**x, owner=g["owner"], outcome=action)
            save_same(folder/(req.slot+".json"), record)
            rows.append(record)
        return rows, calls

    admitted = {item["owner"] for item in pin["enrollment"] if item["admitted"]}
    evaluated = run(evaluate, [g for g in plan["schedule"] if g["owner"] in admitted])
    rows = [r for items, _ in evaluated for r in items]
    audit = [c for _, calls in learned + evaluated for c in calls]
    if (seen != {c["slot"] for c in audit} or len(audit) != len(seen)
            or len(audit) != len({c["response_id"] for c in audit})
            or len(rows) != len(requests) or len(rows)+18 != len(audit)):
        raise ValueError("Unaccounted slots or duplicated identity")
    for call in audit:
        call.update(allowed[call["slot"]])
    return dict(study=STUDY, histories=histories, enrollment=pin["enrollment"], rows=rows), audit


def summarize(plan, report):
    allowed_slots(plan)
    if report["study"] != STUDY:
        raise ValueError("Unregistered run")
    rows, pool, pairs, signs = iter(report["rows"]), blocks(), [], []
    for g, h, e in zip(plan["schedule"], report["histories"], report["enrollment"], strict=True):
        owner = g["owner"]
        prior = anchor(g)
        block = pool[owner-1]
        if h["owner"] != owner or len(h["old"]) != 2:
            raise ValueError("Unexpected history")
        wins = 0
        for i, raw in enumerate(h["old"]):
            result = verify(raw, ledger(block, g, old=i))
            if result["delivered"] != (result["plan"] == prior):
                raise ValueError("Old task changed")
            wins += result["delivered"]
        valid = h["valid_note"] if "valid_note" in h else bool(h["note"])
        admitted = bool(wins and valid)
        if e != dict(owner=owner, wins=wins, valid_note=valid, admitted=admitted):
            raise ValueError("Invalid admission")
        if not admitted:
            continue
        arms = {}
        for x in g["sequence"]:
            row = next(rows, {})
            if {k: v for k, v in row.items() if k != "outcome"} != dict(**x, owner=owner):
                raise ValueError("Missing or unplanned row")
            spec = ledger(block, g, item=x)
            action = verify(row["outcome"], spec)
            arms[x["arm"]] = dict(**action, slot=x["slot"], old=action["plan"] == prior)
            if x["position"] != 2:
                continue
            cost, best = optimize(spec)
            opportunity = x["ledger"] == "growing" and x["width"] >= 2
            primary = x["changed"] and opportunity
            if (best != prior) != primary or cost != (34 if x["changed"] and not opportunity else 22):
                raise ValueError("Unexpected optimum")
            note, off = arms["note"], arms["off"]
            reuse = int(note["old"])-int(off["old"])
            both = note["delivered"] and off["delivered"]
            if primary:
                signs.append(reuse)
            pairs.append(dict(owner=owner, ledger=x["ledger"], changed=x["changed"], width=x["width"],
                              scene=x["scene"], previous=prior, cheapest=best, minimum=cost, **arms,
                              reuse_delta=reuse, delivery_delta=int(note["delivered"])-int(off["delivered"]),
                              excess_delta=note["regret"]-off["regret"] if both else None,
                              primary=reuse if primary else None))
            arms = {}
    if next(rows, None) is not None or len(pairs)*2 != len(report["rows"]) or len(signs)*16 != len(pairs)*3:
        raise ValueError("Unexpected denominator")
    return dict(registered=exact(signs), pairs=pairs)


def qualify(plan):
    with TemporaryDirectory() as directory:
        folder = Path(directory)/"synthetic"
        first = execute(folder, plan, scripted, workers=2)
        second = execute(folder, plan, scripted, workers=1)
        checkpoints = len(list(folder.glob("*.json")))
    report, audit = first
    score = summarize(plan, report)
    if (first != second or len(audit) != CAP or len(score["pairs"]) != 96 or checkpoints != 199
            or score["registered"]["positive"] != 18 or any(x["wins"] != 2 for x in report["enrollment"])
            or any(p["excess_delta"] != (0 if p["primary"] is None else 12) for p in score["pairs"])):
        raise ValueError("Synthetic replay mismatch")
    return dict(synthetic_only=True, model_calls=0, scripted_slots=CAP, scripted_histories=6,
                scripted_matched_sets=96, scripted_baselines=96, graph_reconstructions=192,
                checkpoints=checkpoints, replay_workers=[2, 1], audit_sha256=digest(canonical(audit)),
                signed_sha256=digest(canonical(score)), costly_reuse_pairs=18)
