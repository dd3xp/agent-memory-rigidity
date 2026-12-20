"""Counterfactual task construction, graph representation and native input checks."""
from collections import Counter, defaultdict
import json

from research.build_reuse import canonical, digest
from .diversity_design import BODY_BOUND, GOALS, VIEWS, WIDTHS, aliases
from .diversity_syntax import order_request
from .fixed_menu_control import layouts, panel
from .incumbent_learning import last_turn
from .rebuild_state import start
from .selective_graph import METHODS
from .split_learning import RULES
from .split_prices import inspect
from .split_release import PACKET_BYTES
from .split_tools import FINAL, menu

LABELS = {(w, r): labels for w, r, labels in layouts()}


def sites(menu_seed, width, rotation):
    """Identify workspaces from aliases. A method can label several entries."""
    ids = aliases(menu_seed, 4)
    anchor = ids[METHODS[0]]
    names = [anchor] + sorted(set(ids.values()) - {anchor})
    labels = LABELS[width, rotation]
    return {name: (kind, PACKET_BYTES, "old" if i == 0 else "alternative" if i == 1 else "third")
            for i, (name, kind) in enumerate(zip(names, labels, strict=True))}


def environment(path, reference, target, seed, width, rotation):
    expected = sites(seed, width, rotation)
    task = inspect(panel(path, reference, LABELS[width, rotation]), target)
    start(task)
    if (task.case["anchor"] != next(iter(expected))
            or {m["workspace"]: m["kind"] for m in menu(task)} != {k: v[0] for k, v in expected.items()}
            or len({v[0] for v in expected.values()}) != width):
        raise ValueError("Workspace identity or method drift")
    return task


def presentation(task, slot, facts, text):
    data = dict(operation=FINAL, rules=RULES, state=start(task), current_catalog=task.catalog,
                available_workspaces=menu(task), historical_facts=facts, decisions_left=1,
                actual_tool_receipts=[dict(action=e["action"], status=e["status"]) for e in task.trail])
    if text is not None:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Missing supplemental text")
        data["saved_experience"] = text
    return last_turn(order_request(slot, data))


class InputCheck:
    """Compare native envelopes after removing only the assigned differences."""
    def __init__(self):
        self.pairs = {}
        self.by_goal = {}
        self.shared = {}
        self.spent = Counter()
        self.views = defaultdict(set)

    @staticmethod
    def match(index, key, value):
        if index.setdefault(key, value) != value:
            raise ValueError("Unexpected native input difference")

    def add(self, owner, task, item, facts, texts):
        goal, width, view = (item[k] for k in ("goal", "width", "arm"))
        key = owner, goal, width
        note = texts[view]
        req = presentation(task, item["slot"], facts, note)
        wire = req.wire_bytes()
        body = json.loads(wire)
        part = body["contents"][0]["parts"][0]
        data = json.loads(part["text"])
        if (data["historical_facts"] != json.loads(canonical(facts)) or len(wire) > BODY_BOUND
                or canonical(body) != wire or set(data) != set(req.content)
                or ("saved_experience" in data) != (view == "note")
                or data.pop("saved_experience", None) != note or bool(note) != (view == "note")):
            raise ValueError("Unmatched history, note, serialization or input bound")
        if view in self.views[key]:
            raise ValueError("Duplicate exposure")
        self.views[key].add(view)

        def stamp():
            part["text"] = canonical(data).decode("utf8")
            return digest(canonical(body))

        self.match(self.pairs, key, stamp())
        if goal != "neither" and width > 1:
            self.spent[owner, view, width] += len(wire)
        offered = data["available_workspaces"]
        verified = data["current_catalog"]["verified_workspaces"]
        if offered != verified or len(offered) != 4:
            raise ValueError("Inconsistent menu")
        for entry in offered + verified:
            entry.pop("kind")
        self.match(self.by_goal, (owner, goal), stamp())
        data["current_catalog"].pop("current_view_contract")
        self.match(self.shared, owner, stamp())
        return req

    def verify(self, owners):
        expected = {(h, g, w) for h in owners for g in GOALS for w in WIDTHS}
        if set(self.pairs) != expected or any(x != set(VIEWS) for x in self.views.values()):
            raise ValueError("Missing input pair")
        for h in owners:
            for v in VIEWS:
                sizes = {self.spent[h, v, w] for w in WIDTHS[1:]}
                if len(sizes) != 1 or 0 in sizes:
                    raise ValueError("Unbalanced cumulative method labels")
