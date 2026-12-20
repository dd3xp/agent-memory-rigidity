"""Local-change experiment. An injected adapter is the only source of decisions.
Histories, wire commitments and native replies are private.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
import json
from tempfile import TemporaryDirectory
from pathlib import Path
from threading import Event, Lock

from research.build_reuse import canonical, digest
from .cross_model import invoke, save_same
from .selective_design import SOURCE, STUDY, allowed_slots, assignments, old_slots
from .split_control import edit_mask
from .split_efficiency import measure
from .split_forks import _call
from .split_learning import bind, learn
from .split_prices import inspect, priced_request, reprice, schedules
from .split_tools import FINAL


def _request(base, task, card, item):
    note = card["note"] if item["arm"] == "note" else None
    req = priced_request(base, task, FINAL, facts=card["facts"], note=note)
    req.content["rules"]["catalog"] = (
        "Inspection has already used one action and the catalog charge. "
        "The current catalog is shown. Only the final execute decision remains.")
    return replace(req, slot=item["slot"])


def _neutral(req, card, item):
    data = deepcopy(req.content)
    if (data.pop("saved_experience", None) != (card["note"] if item["arm"] == "note" else None)
            or data["historical_facts"] != card["facts"] or not card["note"]
            or data["decisions_left"] != 1 or data["state"]["actions_left"] != 16
            or data["state"]["workspace"] is not None or data["state"]["staged"]
            or data["prepublication_check"] != ("verified" if item["goal"] == "neither" else "mismatch")):
        raise ValueError("Unmatched exposure or residual state")
    base = replace(req, content=data).payload_sha256
    data["current_catalog"].pop("current_view_contract")
    data.pop("prepublication_check")
    for menu in (data["available_workspaces"], data["current_catalog"]["verified_workspaces"]):
        for workspace in menu:
            workspace.pop("bytes_per_artifact")
    return base, replace(req, content=data).payload_sha256


def prepare(root, plan, histories):
    """Rebuild actual old outcomes before joining any note to held-out data."""
    allowed_slots(plan)
    bank, enrollment = bind(root / "bound", assignments(), plan["roster_sha256"], histories,
                            digest(canonical(histories)), cache="cold")
    tasks, requests, matched, neutral = {}, {}, {}, {}
    for group in plan["schedule"]:
        owner, name = group["owner"], group["name"]
        if owner not in bank:
            continue
        key = group["panel"], group["width"]
        siblings, card = bank[owner].inputs(key)
        old = tuple(next(iter(siblings.values())).recipe.split("|"))
        for target, base in siblings.items():
            goal = edit_mask(old, target)
            if goal not in group["goals"]:
                continue
            fees = schedules(list(base.families), base.case["anchor"], group["alternative"])
            trial = reprice(base, root / "tasks" / name / goal, fees[group["price"]])
            tasks[name, goal] = task = inspect(trial, target)
            for item in group["sequence"]:
                if item["goal"] != goal:
                    continue
                req = _request(base, task, card, item)
                pair, same = _neutral(req, card, item)
                if (matched.setdefault((name, goal), pair) != pair
                        or neutral.setdefault((owner, key), same) != same):
                    raise ValueError("Different payload beyond note, current rules, check and prices")
                requests[item["slot"]] = req
    if (len(requests) != 50 * len(bank) or len(matched)*2 != len(requests)
            or len({q.payload_sha256 for q in requests.values()}) != len(requests)):
        raise ValueError("Wrong or repeated evaluation inputs")
    return tasks, requests, enrollment


def _run(folder, temp, plan, adapter, workers):
    allowed = allowed_slots(plan)
    paused, mutex, seen = Event(), Lock(), set()

    def guarded(req):
        with mutex:
            if paused.is_set() or req.slot in seen or req.slot not in allowed or req.model != SOURCE:
                raise ValueError("Stopped, reused or unplanned decision")
            seen.add(req.slot)
        expected = req.sha256
        try:
            reply = adapter(req)
            if expected != req.sha256 or not reply.attempts:
                raise ValueError("Changed request or missing attempt")
            return reply
        except BaseException:
            paused.set()
            raise

    def stop_on_error(function):
        def run(item):
            try:
                return function(item)
            except BaseException:
                paused.set()
                raise
        return run

    @stop_on_error
    def acquire(p):
        owner = p.lesson.owner
        calls = []
        mapping = old_slots(owner)

        def call(req):
            wrapped = replace(req, slot=mapping[req.slot])
            _, reply, _ = invoke(guarded, wrapped, calls)
            return reply

        history = learn(temp / "learning" / str(owner), p.lesson, call)
        save_same(folder / f"history-{owner}.json", json.loads(canonical(history)))
        return history, calls

    with ThreadPoolExecutor(max_workers=workers) as pool:
        sources = list(pool.map(acquire, assignments()))
    histories = [history for history, _ in sources]
    audit = [c for _, calls in sources for c in calls]
    tasks, locked, enrollment = prepare(temp / "pairing", plan, histories)
    save_same(folder / "locked.json", dict(roster=plan["roster_sha256"], enrollment=enrollment,
              histories=digest(canonical(histories)), inputs={k: q.sha256 for k, q in locked.items()}))

    @stop_on_error
    def run_group(g):
        outcomes, calls = [], []
        for item in g["sequence"]:
            req = locked[item["slot"]]
            answer, failure = _call(guarded, req, calls)
            task = tasks[g["name"], item["goal"]]
            reason = {"model_blocked": "refusal", "model_output_limit": "output_limit",
                      "model_invalid_tool": "invalid", "invalid_response": "invalid", None: "execute"}[failure]
            commands = None if failure else [" ".join(c) for c in answer["actions"]]
            result = measure(task, g["alternative"], reason, commands)
            if result["goal"] != item["goal"]:
                raise ValueError("Incorrect local change")
            record = dict(**item, group=g["name"], commands=commands, outcome=result)
            save_same(folder / (req.slot+".json"), record)
            outcomes.append(record)
        return outcomes, calls

    eligible = {h["owner"] for h in enrollment["rows"] if h["staged"]}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(run_group, [g for g in plan["schedule"] if g["owner"] in eligible]))
    audit += [c for _, calls in results for c in calls]
    rows = [r for outcomes, _ in results for r in outcomes]
    ids = [c["response_id"] for c in audit if c["response_id"]]
    if (len(seen) != len(audit) or seen != {c["slot"] for c in audit} or len(ids) != len(set(ids))
            or len(rows) != len(locked) or len(audit) != enrollment["counts"]["decisions"] + len(rows)):
        raise ValueError("Lost, duplicated or foreign decisions")
    for c in audit:
        c.update(allowed[c["slot"]])
    return json.loads(canonical(dict(study=STUDY, histories=histories, enrollment=enrollment, rows=rows))), audit


def execute(folder, plan, adapter, *, workers=1):
    if type(workers) is not int or workers not in range(1, 5):
        raise ValueError("Out-of-range concurrency")
    with TemporaryDirectory() as td:
        return _run(folder, Path(td), plan, adapter, workers)
