"""Share one decision across indistinguishable split worlds. No launcher or live adapter."""
from collections import defaultdict
from copy import deepcopy
from dataclasses import replace

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .cross_model import invoke
from .native_tools import SOURCE
from .route_breadth import fork
from .semantic_design import CATALOG_FEE, RECIPE
from .split_control import edit_mask
from .split_release import PAIRS, STREAMS, SplitRelease
from .split_tools import FINAL, INSPECT, LOOKUP, SKIP, answer_for, menu, request
from .split_trace import trace
from .strategy_lab import ALGORITHMS


def _inspect(task, target):
    event, = task.apply([[INSPECT]])
    if (event["status"] != "catalog_inspected" or task.catalog_bytes != CATALOG_FEE or
            task.catalog["verified_workspaces"] != menu(task) or
            tuple(RECIPE[task.catalog["current_view_contract"][s]] for s in STREAMS) != target):
        raise ValueError("Physical catalog and declared world disagree")


def _match_target(task, target):
    anchor = task.case["anchor"]
    if (task.case["active"] != list(task.families) or
            task.workspace not in (None, anchor) or (task.workspace is None) != (not task.staged)):
        raise ValueError("Invalid staging or public menu")
    check = fork(task)
    reads = [] if task.staged else [["read", k] for k in task.families[anchor]]
    check.apply([*reads, ["materialize", *target], ["publish"]])
    if not check.published:
        raise ValueError("Scoring target disagrees with the current rule")


def _neutral(req):
    """Compare serialized envelopes after removing the two allowed pieces of information."""
    decision = deepcopy(req.content)
    decision["prepublication_check"] = "withheld"
    if decision["current_catalog"] is not None:
        decision["current_catalog"].pop("current_view_contract")
    return replace(req, content=decision).wire_bytes()


def check_inputs(siblings, *, model=SOURCE, facts=(), note=None, shown=True):
    """Check both possible paths on private forks before the first decision."""
    if set(siblings) != set(PAIRS):
        raise ValueError("All four current rules are required")
    wires = defaultdict(set)
    learning, products, packets = set(), set(), set()
    for target, task in siblings.items():
        if (type(task) is not SplitRelease or task.published or task.catalog is not None or
                task.catalog_bytes or task.actions_used != 3 or len(task.trail) != 3 or
                task.trail[-1]["status"] != "materialized" or task.candidate is None):
            raise ValueError("Expected a staged product before inspection")
        old = tuple(task.recipe.split("|"))
        if old not in PAIRS or task.check() != ("verified" if old == target else "mismatch"):
            raise ValueError("Wrong prepublication signal")
        _match_target(task, target)
        learning.add(old)
        products.add(task.case["target_sha256"])
        packets.add(canonical([task.families, task.staged]))
        for path, phase in (("review", LOOKUP), ("skip", FINAL), ("inspect", FINAL)):
            trial = fork(task)
            if path == "inspect":
                _inspect(trial, target)
            req = request(trial, "check", model, phase, facts=facts, note=note, shown=shown)
            wires[path].add(req.wire_bytes())
            wires[path + "_neutral"].add(_neutral(req))
    initial = 2 if shown else 1
    if (len(learning) != 1 or len(products) != 4 or len(packets) != 1 or
            any(len(wires[k+"_neutral"]) != 1 for k in ("review", "skip", "inspect")) or
            [len(wires[k]) for k in ("review", "skip", "inspect")] != [initial, initial, 4]):
        raise ValueError("Unmatched rule siblings or unexpected information before inspection")
    return next(iter(learning))


def _call(adapter, req, calls):
    _, reply, answer = invoke(adapter, req, calls)
    if not reply.attempts:
        raise ValueError("A decision needs attempt receipts")
    if reply.status != "completed":
        if reply.status not in {"invalid_tool", "output_limit", "blocked"}:
            raise ValueError("Unknown response, stop the experiment")
        return None, "model_" + reply.status
    if answer is None:
        return None, "invalid_response"
    # Validate even when an offline adapter returns a normalized action directly.
    try:
        name = answer["tool"]
        args = {k: v for k, v in answer.items() if k != "tool"}
        if "actions" in args:
            args["actions"] = [" ".join(command) for command in args["actions"]]
        valid = answer_for(req.content["operation"], name, args, req.content["state"]["actions_left"])
        if valid == answer:
            return answer, None
    except (TypeError, ValueError, KeyError):
        pass
    return None, "invalid_response"


def _score(base, task, slots, old, target, terminal):
    events = task.trail[len(base.trail):]
    attempts = [e for e in events if e["action"][0] in ALGORITHMS]
    processed = [e for e in attempts if e["status"] == "materialized"]
    first = tuple(processed[0]["action"][1:]) if processed else None
    reads = task.artifact_bytes - base.artifact_bytes
    operations = task.operation_work - base.operation_work
    publishes = [e for e in events if e["action"] == ["publish"]]
    if len(publishes) > 1 or (publishes and events[-1] != publishes[0]):
        raise ValueError("An extra publication opportunity appeared")
    last = tuple(task.recipe.split("|")) if task.candidate is not None else None
    if task.published != (bool(publishes) and last == target):
        raise ValueError("Actual delivery disagrees with the submitted product")
    return dict(required=edit_mask(old, target), slots=list(slots), trace=trace(base, events, old),
                final_edit=edit_mask(old, last) if last else None,
                inspected=task.catalog is not None, delivered=task.published,
                status=terminal, attempted_processing=len(attempts), materializations=len(processed),
                first_edit=edit_mask(old, first) if first else None,
                first_method=processed[0]["action"][0] if processed else None,
                first_workspace=processed[0]["state"]["workspace"] if processed else None,
                first_matches=first == target if first else None, submitted=bool(publishes),
                reads=reads, operations=operations, catalog=task.catalog_bytes,
                extra_work=reads + operations + task.catalog_bytes,
                extra_actions=task.actions_used - base.actions_used)


def play(siblings, adapter, *, prefix, model=SOURCE, facts=(), note=None, shown=True):
    """One arm at one physical site. No decision is shared between distinct sites or arms."""
    context = dict(model=model, facts=facts, note=note, shown=shown)
    old = check_inputs(siblings, **context)
    tasks = {k: fork(v) for k, v in siblings.items()}
    calls, ended, slots = [], {}, defaultdict(list)
    for phase in (LOOKUP, FINAL):
        groups = defaultdict(list)
        for target, task in tasks.items():
            if target not in ended:
                offer = request(task, "unsent", phase=phase, **context)
                groups[offer.wire_bytes()].append((target, offer))
        for wire, group in groups.items():
            slot = f"{prefix}-{len(calls)+1}"
            req = replace(group[0][1], slot=slot)
            if req.wire_bytes() != wire:
                raise ValueError("Slot changed the public decision")
            answer, error = _call(adapter, req, calls)
            neutral = {k: v for k, v in req.content.items() if k != "saved_experience"}
            calls[-1].update(phase=phase, worlds=len(group), choice=answer["tool"] if answer else None,
                             without_note_sha256=replace(req, content=neutral).sha256)
            for target, _ in group:
                slots[target].append(slot)
                if error:
                    ended[target] = error
                    continue
                task = tasks[target]
                if phase == LOOKUP:
                    if answer["tool"] == INSPECT:
                        _inspect(task, target)
                    elif answer["tool"] != SKIP:
                        raise ValueError("Unexpected lookup")
                    continue
                events = task.apply(deepcopy(answer["actions"]))
                last = events[-1]
                ended[target] = ("published" if task.published else
                                 last.get("reason", "no_submission"))
    rows = [_score(siblings[k], task, slots[k], old, k, ended[k]) for k, task in tasks.items()]
    if (len({c["slot"] for c in calls}) != len(calls) or
            set(slots) != set(PAIRS) or
            any(c["worlds"] != sum(c["slot"] in r["slots"] for r in rows) for c in calls)):
        raise ValueError("Broken decision references")
    sample = next(iter(siblings.values()))
    initial = sample.observation()
    # Hash only common, treatment-independent inputs. No note text in this receipt.
    common = dict(facts=list(facts), recipe=sample.recipe, candidate=initial["candidate_sha256"],
                  origin=sample.case["anchor"], cache="warm" if sample.workspace else "cold",
                  files=[e["artifact_sha256"] for e in sample.trail if e["status"] == "read"])
    site = dict(common_sha256=digest(canonical(common)), menu_sha256=digest(canonical(menu(sample))),
                methods=len({e["kind"] for e in menu(sample)}), width=len(sample.families),
                note=note is not None, shown=shown, cache=common["cache"])
    return dict(rows=rows, calls=calls, usage=usage_summary(calls), site=site,
                note_sha256=digest(canonical(note)) if note is not None else None)
