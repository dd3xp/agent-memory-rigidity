"""Validate inherited evidence and the visible pair before executing any new slot."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock

from research.build_reuse import canonical, digest
from .pair36_design import BODY_BOUND, CAP, SOURCE, STUDY, VIEWS, allowed_slots
from .common34_trial import Masks, bind
from .common34_design import sources
from .cross_model import save_same
from .diversity_state import environment, presentation
from .rebuild_state import measure, products
from .split_control import edit_mask
from .split_forks import _call
from .split_learning import _inputs, _reserve
from .split_release import CONTRACTS, PAIRS, STREAMS, build


def excerpt(events):
    """Use only the final operation actually published in the earliest successful episode."""
    if len(events) != 2:
        raise ValueError("Missing learning episode")
    fact = next((e for e in events if e["outcome"] == "delivered"), None)
    if not fact or len(fact["events"]) < 2:
        raise ValueError("No prior publication")
    step, end = fact["events"][-2:]
    action = step["action"]
    if (end["status"] != "published" or end["action"] != ["publish"]
            or step["status"] != "materialized" or len(action) != 3 or action[0] != "materialize"
            or tuple(action[1:]) not in PAIRS):
        raise ValueError("No verified final operation")
    views = fact["observed_catalog"]["current_view_contract"]
    if views != {s: CONTRACTS[k] for s, k in zip(STREAMS, action[1:], strict=True)}:
        raise ValueError("Old order does not match observed catalog")
    return dict(current_view_contract=dict(views), final_action=list(action), outcome=fact["outcome"])


def examples(group, schedule, banks):
    donor = schedule[group["donor"]-1]
    data = banks[donor["owner"]]
    if (len(data) != 8 or donor["owner"] != group["donor"]
            or set(donor["sources"]) & set(group["sources"])):
        raise ValueError("Examples must come from independent histories")
    result = {}
    for i, index in enumerate(donor["contracts"]):
        item = excerpt(data[2*i:2*i+2])
        if tuple(item["final_action"][1:]) != PAIRS[index]:
            raise ValueError("Incorrect example source")
        result[index] = item
    if set(result) != set(range(4)):
        raise ValueError("All four prior products required")
    return result


def display(item, records):
    a, b = sources(item["target"])["east"], sources(item["target"])["west"]
    if item["first_example"] not in ("east", "west"):
        raise ValueError("Unknown display order")
    keys = (a, b) if item["first_example"] == "east" else (b, a)
    return [records[k] for k in keys]


class SplitMasks(Masks):
    """One field may change within scene. Across targets the common examples also change."""
    def add(self, group, item, request, notes, facts):
        arm, target, width = (item[k] for k in ("arm", "target", "width"))
        scene = group["owner"], target, width
        owners = dict(zip(group["contracts"], group["sources"], strict=True))
        origin = sources(target)[arm]
        expected = owners.get(origin)
        if (item["reference"] != target ^ 2 or item["source_order"] != origin
                or item["note_owner"] != expected or arm in self.views[scene]
                or request.slot != item["slot"]):
            raise ValueError("Wrong or repeated source")
        self.views[scene].add(arm)
        wire = request.wire_bytes()
        body = json.loads(wire)
        part = body["contents"][0]["parts"][0]
        data = json.loads(part["text"])
        if (canonical(body) != wire or len(wire) > BODY_BOUND or len(facts) != 2
                or len(canonical(facts)) != 339 or canonical(data["historical_facts"]) != canonical(facts)
                or data["state"]["actions_left"] != 19 or data["decisions_left"] != 1
                or ("saved_experience" in data) != (expected is not None)
                or data.pop("saved_experience", None) != (None if expected is None else notes[expected])):
            raise ValueError("Changed demonstration or note")
        self.check(self.scene, scene, part, body, data)
        views = data["current_catalog"].pop("current_view_contract")
        if views != dict(zip(STREAMS, (CONTRACTS[k] for k in PAIRS[target]), strict=True)):
            raise ValueError("Unexpected present requirement")
        shown = data.pop("historical_facts")
        masks = [edit_mask(PAIRS[target], tuple(e["final_action"][1:])) for e in shown]
        if set(masks) != {"east", "west"} or masks[0] != item["first_example"]:
            raise ValueError("Unbalanced or joint example leaked")
        self.check(self.mirror, (group["owner"], width), part, body, data)
        offered, menus = data["available_workspaces"], data["current_catalog"]["verified_workspaces"]
        if offered != menus or len(offered) != 4:
            raise ValueError("Unmatched menu")
        for e in offered+menus:
            e.pop("kind")
        self.check(self.block, group["owner"], part, body, data)


def prepare(root, plan, histories):
    allowed_slots(plan)
    notes, banks, seen, enrollment = bind(root/"verified", plan["schedule"], histories)
    if enrollment["blocks"] != [1, 2, 3, 4] or len(notes) != 16:
        raise ValueError("Every archived author must remain available")
    tasks, requests = {}, {}
    masks = SplitMasks()
    for group in plan["schedule"]:
        name = group["name"]
        records = examples(group, plan["schedule"], banks)
        references, invariant = {}, None
        seed = group["menu_seed"]
        for item in group["sequence"]:
            idx, w = item["target"], item["width"]
            current, old = PAIRS[idx], PAIRS[item["reference"]]
            key = name, idx, w
            if key not in tasks:
                here = root/name/str(idx)
                if idx not in references:
                    references[idx] = build(here/"ref", group["heldout"], seed, "distinct", 4, current)
                task = environment(here/str(w), references[idx], current, seed, w, item["rotation"])
                hashes = products(task, old)
                files = _inputs(task)
                absolute = {edit_mask(old, recipe): i for i, recipe in enumerate(PAIRS)}
                stamp = (files, {k: absolute[v] for k, v in hashes.items()})
                if invariant is None:
                    invariant = stamp
                    _reserve(seen, files)
                if (stamp != invariant or len(hashes) != 4 or hashes[task.case["target_sha256"]] != item["goal"]
                        or item["goal"] != "east"):
                    raise ValueError("Different files, missing product or wrong target")
                tasks[key] = task, old, hashes
            owner = item["note_owner"]
            facts = display(item, records)
            req = presentation(tasks[key][0], item["slot"], facts, notes[owner] if owner else None)
            masks.add(group, item, req, notes, facts)
            requests[item["slot"]] = req
    if (len(tasks) != 32 or len(requests) != CAP or len(masks.scene) != 32 or len(masks.mirror) != 16
            or set(masks.block) != {1, 2, 3, 4} or any(v != set(VIEWS) for v in masks.views.values())):
        raise ValueError("Incomplete matched comparisons")
    return tasks, requests, enrollment


def _run(folder, temp, plan, adapter, workers, histories):
    allowed = allowed_slots(plan)
    paused, mutex, seen = Event(), Lock(), set()

    def guarded(req):
        with mutex:
            if paused.is_set() or req.slot in seen or req.slot not in allowed or req.model != SOURCE:
                raise ValueError("Stopped, reused or unplanned decision")
            seen.add(req.slot)
        expected = req.sha256
        try:
            if len(req.wire_bytes()) > BODY_BOUND:
                raise ValueError("Inputs cannot be truncated")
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

    tasks, locked, enrollment = prepare(temp / "pairing", plan, histories)
    save_same(folder / "locked.json", dict(roster=plan["roster_sha256"], enrollment=enrollment,
              histories=digest(canonical(histories)), inputs={k: q.sha256 for k, q in locked.items()}))

    @stop_on_error
    def run_group(g):
        outcomes, calls = [], []
        for item in g["sequence"]:
            req = locked[item["slot"]]
            answer, failure = _call(guarded, req, calls)
            task, old, hashes = tasks[g["name"], item["target"], item["width"]]
            reason = {"model_blocked": "refusal", "model_output_limit": "output_limit",
                      "model_invalid_tool": "invalid", "invalid_response": "invalid", None: "execute"}[failure]
            commands = None if failure else [" ".join(c) for c in answer["actions"]]
            other = next(k for k in task.families if k != task.case["anchor"])
            result = measure(task, old, other, reason, commands, hashes)
            if result["goal"] != item["goal"]:
                raise ValueError("Incorrect local change")
            record = dict(**item, group=g["name"], commands=commands, outcome=result)
            save_same(folder / (req.slot+".json"), record)
            outcomes.append(record)
        return outcomes, calls

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(run_group, plan["schedule"]))
    audit = [c for _, calls in results for c in calls]
    rows = [r for outcomes, _ in results for r in outcomes]
    ids = [c["response_id"] for c in audit if c["response_id"]]
    if (len(seen) != len(audit) or seen != {c["slot"] for c in audit} or len(ids) != len(audit) or len(ids) != len(set(ids))
            or len(rows) != len(locked) or len(rows) != CAP or len(audit) != CAP):
        raise ValueError("Lost, duplicated or foreign decisions")
    for c in audit:
        c.update(allowed[c["slot"]])
    return json.loads(canonical(dict(study=STUDY, history_sha256=digest(canonical(histories)),
                                     prior_enrollment=enrollment, rows=rows))), audit


def execute(folder, plan, adapter, *, histories, workers=1):
    if type(workers) is not int or workers not in range(1, 5):
        raise ValueError("Out-of-range concurrency")
    with TemporaryDirectory() as td:
        return _run(folder, Path(td), plan, adapter, workers, histories)
