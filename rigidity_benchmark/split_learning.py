"""Offline acquisition and replay of split-release histories. Returned records are private."""
from copy import deepcopy
from dataclasses import asdict, dataclass, field
import json

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .cross_model import invoke
from .native_tools import SOURCE, ToolRequest
from .persistence_design import MENU
from .review_routes import at_review
from .runner import Reply
from .split_control import process
from .split_forks import _call, check_inputs
from .split_release import PAIRS, build
from .split_tools import FINAL, INSPECT, INSTRUCTIONS, LOOKUP, SplitRequest, menu

# Old tasks start empty. They do not have a candidate or a prepublication check.
RULES = {k: v for k, v in INSTRUCTIONS.items() if k not in ("review", "state")}
RULES["start"] = "Start with no files and no product. Historical facts concern previous releases only."


@dataclass(frozen=True)
class Lesson:
    owner: int
    seeds: tuple
    orders: tuple


@dataclass(frozen=True)
class Assignment:
    lesson: Lesson
    heldout: int
    menu_seed: int


@dataclass(frozen=True)
class BoundHistory:
    source_episode: int
    _panels: dict = field(repr=False)
    _card: bytes = field(repr=False)

    def inputs(self, menu_key):
        """Give each use an independent copy of the witnessed states and private input."""
        return deepcopy(self._panels[menu_key]), json.loads(self._card)


def enrollment(plans, *, cache):
    """Commit the whole roster including unused inputs before collecting any old decisions."""
    owners, seeds = set(), set()
    if not plans or cache not in ("cold", "warm"):
        raise ValueError("Empty roster or unknown cache")
    for p in plans:
        h = p.lesson
        inputs = (*h.seeds, p.heldout)
        if (any(type(x) is not int or x <= 0 for x in (h.owner, p.menu_seed, *inputs))
                or h.owner in owners or h.orders not in PAIRS or len(h.seeds) != 2
                or len(set(inputs)) != 3 or seeds.intersection(inputs)):
            raise ValueError("Duplicate source, reused data or invalid assignment")
        owners.add(h.owner)
        seeds.update(inputs)
    return digest(canonical(dict(plans=[asdict(p) for p in plans], cache=cache, menus=MENU,
                                 model=SOURCE, protocol="split-learning-control-v1")))


def _inputs(task):
    # The anchor always has the base and updates. Ignore randomized workspace names.
    return tuple(sorted(v["file"]["sha256"] for v in task.families[task.case["anchor"]].values()))


def _episode(task, prefix, facts, adapter, calls):
    terminal = "not_submitted"
    for phase in (LOOKUP, FINAL):
        content = dict(operation=phase, rules=RULES, state=task.observation(),
                       available_workspaces=menu(task), current_catalog=task.catalog,
                       historical_facts=facts, decisions_left=2 if phase == LOOKUP else 1,
                       actual_tool_receipts=[dict(action=e["action"], status=e["status"]) for e in task.trail])
        req = SplitRequest(f"{prefix}-{phase}", SOURCE, deepcopy(content))
        answer, error = _call(adapter, req, calls)
        if error:
            terminal = error
            break
        if phase == LOOKUP:
            if answer["tool"] == INSPECT:
                task.apply([[INSPECT]])
        else:
            last = task.apply(answer["actions"])[-1]
            terminal = "delivered" if task.published else last.get("reason", terminal)
    # No hidden key, reference product, private response, directory path or request ID in the fact card.
    events = [{k: e[k] for k in ("action", "status", "reason") if k in e} for e in task.trail]
    return dict(outcome=terminal, events=events, observed_catalog=task.catalog,
                work=task.artifact_bytes + task.catalog_bytes + task.operation_work)


def _write(slot, facts, adapter, calls):
    data = dict(operation="save_workflow_memory", historical_episodes=deepcopy(facts), word_limit=160,
                goal="Save a reusable procedure grounded only in these two episodes. State its limits.")
    _, reply, answer = invoke(adapter, ToolRequest(slot, SOURCE, data), calls)
    if reply.status not in ("completed", "invalid_tool", "output_limit", "blocked"):
        raise ValueError("Unresolved writer response")
    if reply.status == "completed" and answer and set(answer) == {"workflow"}:
        note = answer["workflow"]
        if isinstance(note, str) and 1 <= len(note.split()) <= 160:
            return note
    return None


def learn(root, lesson, adapter):
    """Only the two previous environments and an injected decision function are available here."""
    decisions, calls, facts, inputs = [], [], [], []

    def capture(req):
        expected = req.sha256
        reply = adapter(req)
        if (not reply.attempts or expected != req.sha256 or
                not all(isinstance(a.get("usage"), dict) and a.get("status") for a in reply.attempts)):
            raise ValueError("Missing attempt or mutated input")
        decisions.append(dict(slot=req.slot, request_sha256=expected, reply=asdict(reply)))
        return reply

    if (len(lesson.seeds) != 2 or lesson.seeds[0] == lesson.seeds[1]
            or type(lesson.owner) is not int or lesson.owner <= 0):
        raise ValueError("Two distinct old releases and a valid owner required")
    prefix = f"old-{lesson.owner}"
    for i, seed in enumerate(lesson.seeds):
        task = build(root / str(i), seed, seed+37, "distinct", 1, lesson.orders)
        inputs.append(_inputs(task))
        facts.append(_episode(task, f"{prefix}-{i}", facts, capture, calls))
    note = _write(prefix+"-write", facts, capture, calls)
    return dict(owner=lesson.owner, inputs=inputs, facts=facts, note=note, decisions=decisions,
                usage=usage_summary(calls))


def _replay(root, lesson, history):
    decisions = iter(history["decisions"])

    def archived(req):
        entry = next(decisions, None)
        if not entry or entry["slot"] != req.slot or entry["request_sha256"] != req.sha256:
            raise ValueError("Missing, foreign or mismatched historical decision")
        return Reply(**entry["reply"])

    rebuilt = learn(root, lesson, archived)
    if next(decisions, None) is not None or canonical(rebuilt) != canonical(history):
        raise ValueError("Archived replies cannot reproduce the claimed learning record")
    return rebuilt


def _witness(facts):
    """Source only from the final computation of an actually delivered old product."""
    deliveries = []
    for i, fact in enumerate(facts):
        if fact["outcome"] != "delivered":
            continue
        steps = fact["events"]
        if (steps[-1]["status"] != "published" or steps[-2]["status"] != "materialized"
                or steps[-2]["action"][0] != "materialize"):
            raise ValueError("Missing publication witness")
        deliveries.append((i, tuple(steps[-2]["action"][1:])))
    if len({pair for _, pair in deliveries}) > 1:
        raise ValueError("Incompatible observed orders")
    return deliveries


def _reserve(seen, stamps):
    if len(set(stamps)) != 2 or seen.intersection(stamps):
        raise ValueError("Reused physical input")
    seen.update(stamps)


def _stage(root, plan, history, old, seen, cache):
    panels = {}
    inputs = set()
    products = set()
    for panel, width in MENU:
        siblings = {}
        for i, target in enumerate(PAIRS):
            folder = root / f"{panel}-{width}" / str(i)
            kind = "distinct" if panel == "shared" else panel
            task = build(folder, plan.heldout, plan.menu_seed, kind, width, target)
            inputs.add(_inputs(task))
            process(task, task.case["anchor"], old)
            products.add(task.observation()["candidate_sha256"])
            siblings[target] = at_review(task, cache)
        for note in (None, history["note"]):
            if check_inputs(siblings, facts=history["facts"], note=note) != old:
                raise ValueError("Staged order differs from the delivery witness")
        panels[panel, width] = siblings
    if len(inputs) != 1 or len(products) != 1:
        raise ValueError("Different physical inputs or staged products across menus")
    _reserve(seen, inputs.pop())
    return panels


def bind(root, plans, roster_sha256, histories, records_sha256, *, cache):
    """Verify every assigned history before staging any held-out release. No model adapter."""
    if (enrollment(plans, cache=cache) != roster_sha256 or len(histories) != len(plans)
            or digest(canonical(histories)) != records_sha256):
        raise ValueError("Different roster, records or invalid cache")
    checked, seen = [], set()
    for plan, h in zip(plans, histories, strict=True):
        owner = plan.lesson.owner
        if h["owner"] != owner:
            raise ValueError("Wrong history owner")
        verified = _replay(root / "replay" / str(owner), plan.lesson, h)
        for stamps in verified["inputs"]:
            _reserve(seen, stamps)
        checked.append((plan, verified, _witness(verified["facts"])))

    counts = dict(enrolled=len(plans), old_attempted=0, fact_cards=0, old_delivered=0,
                  old_computed=0, old_operations=0, old_submitted=0, writes=0,
                  with_delivery=0, with_note=0, both_delivered_with_note=0, eligible=0,
                  staged_products=0, menus=0, worlds=0, decisions=0, attempts=0)
    states, rows = {}, []
    for plan, history, deliveries in checked:
        owner = plan.lesson.owner
        wrote = history["note"] is not None
        use = bool(deliveries and wrote)
        bill = history["usage"][SOURCE]
        counts["writes"] += 1
        counts["old_attempted"] += len(plan.lesson.seeds)
        for fact in history["facts"]:
            counts["fact_cards"] += 1
            computed = sum(e["status"] == "materialized" for e in fact["events"])
            counts["old_computed"] += computed > 0
            counts["old_operations"] += computed
            counts["old_submitted"] += any(e["action"] == ["publish"] for e in fact["events"])
        counts["old_delivered"] += len(deliveries)
        counts["with_delivery"] += bool(deliveries)
        counts["with_note"] += wrote
        counts["both_delivered_with_note"] += wrote and len(deliveries) == 2
        counts["eligible"] += use
        counts["decisions"] += bill["decisions"]
        counts["attempts"] += bill["physical_requests"]
        rows.append(dict(owner=owner, deliveries=len(deliveries), note=wrote, staged=use))
        if use:
            index, order = deliveries[-1]
            panels = _stage(root / "heldout" / str(owner), plan, history, order, seen, cache)
            private = canonical(dict(facts=history["facts"], note=history["note"]))
            states[owner] = BoundHistory(index+1, panels, private)
            counts["staged_products"] += 1
            counts["menus"] += len(panels)
            counts["worlds"] += sum(map(len, panels.values()))
    return states, dict(counts=counts, rows=rows)
