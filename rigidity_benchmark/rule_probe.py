"""An optional outcome prediction attached to a decision in an offline physical task."""
from dataclasses import dataclass
from itertools import product

from .record_semantics import materialize
from .semantic_design import MAX_ACTIONS, MAX_TURNS, RECIPE
from .semantic_graph import cheapest_completion
from .semantic_task import SemanticTask


@dataclass(frozen=True)
class Question:
    before: int
    after: int
    query: str
    choices: tuple[str, str]

    def __post_init__(self):
        if (any(type(x) is not int or x not in (0, 1) for x in (self.before, self.after))
                or self.query not in ("present", "missing")
                or self.choices not in (("yes", "no"), ("no", "yes"))):
            raise ValueError("Invalid prediction format")

    def public(self):
        # One record, two observations. Neither the world nor the correct option is encoded.
        return {"visible_in_order": [self.before, self.after], "is_final_record": self.query,
                "choices": list(self.choices)}

    def key(self, contract):
        """Private grader. Never include its output in tool feedback."""
        def row(flag, value):
            return {"id": "q", "visible": bool(flag), "value": value}
        present = bool(materialize([row(self.before, 1)], [row(self.after, 2)], contract))
        answer = "yes" if present == (self.query == "present") else "no"
        return self.choices.index(answer)

    @property
    def diagnostic(self):
        return self.key("latest_state") != self.key("visible_events")


def matched_items():
    """Every polarity and answer permutation has two matched control strata."""
    for control, query, choices in product((0, 1), ("present", "missing"), (("yes", "no"), ("no", "yes"))):
        yield Question(1, 0, query, choices), Question(control, control, query, choices)


def eligible(state, timing):
    if timing not in ("receipt", "staged", "attached"):
        raise ValueError("Unknown timing")
    if not state["catalog_known"] or not state["minimum"]:
        return False
    return timing in ("receipt", "attached") or (
        {"base", "events"} <= set(state["coverage"]) and state["candidate"] == "none"
    )


class ProbeSession:
    """A single prediction without an extra feedback turn. No transport is involved."""

    def __init__(self, task: SemanticTask, item: Question | None, timing="receipt"):
        if task.trail or task.actions_used:
            raise ValueError("Start with a fresh task")
        self.task = task
        self.item = item
        self.timing = timing
        self.turn = 0
        self.opportunity = self.receipt = None
        self.response = "baseline" if item is None else "no_opportunity"
        self.processing = []
        self.repair_after = None
        self.publications = []
        self.bypass_read = False
        self.rejected = 0
        self.offered = []
        self.ignored_early_answers = 0

    def _available(self):
        task = self.task
        if (self.opportunity is not None or task.published or self.turn >= MAX_TURNS
                or task.catalog is None or self.processing):
            return False
        state = task.graph_state()
        state["catalog_known"] = True
        state["minimum"] = cheapest_completion(task.layout, task.case, state,
                                                decisions_remaining=MAX_TURNS - self.turn)
        return eligible(state, self.timing)

    def question(self):
        return self.item.public() if self.item is not None and self._available() else None

    def decide(self, *, actions, **fields):
        """Receive both fields at once. An absent or invalid prediction cannot block actions."""
        task = self.task
        if task.published or self.turn >= MAX_TURNS or task.actions_used >= MAX_ACTIONS:
            raise ValueError("No decision remains")
        if set(fields) - {"prediction"} or not isinstance(actions, list) or not actions:
            raise ValueError("Malformed decision")
        available = self._available()
        if "prediction" in fields and (not available or self.item is None):
            raise ValueError("Unrequested prediction")
        self.turn += 1
        events = task.apply(actions)
        if available and self.item is not None:
            self.offered.append(self.turn)
        # In the attached variant the field is visible before choosing any commands.
        # Grade only the response attached to actual processing, never infer a choice.
        if self.timing == "attached" and not any(e["status"] == "materialized" for e in events):
            self.ignored_early_answers += int("prediction" in fields)
            available = False
        if available:
            self.opportunity = self.turn
            if self.item is not None:
                value = fields.get("prediction")
                if "prediction" not in fields:
                    self.response = "missing"
                elif type(value) is not int or value not in (0, 1):
                    self.response = "invalid"
                else:
                    self.response = "right" if value == self.item.key(task.case["contract"]) else "wrong"
        new_error = False
        for event in events:
            if event["status"] == "catalog_inspected":
                self.receipt = self.turn
            if event["status"] == "materialized":
                current = event["action"][1] == RECIPE[task.case["contract"]]
                self.processing.append((self.turn, current))
                new_error |= not current
            if event["status"] == "read" and event["state"]["recipe"] == "snapshot":
                self.bypass_read = True
            if event["action"] == ["publish"]:
                self.publications.append(self.turn)
            self.rejected += event["status"] == "rejected"
        if new_error and self.repair_after is None:
            if task.graph_state()["candidate"] == "correct":
                self.repair_after = "revised_same_batch"
            else:
                completion = cheapest_completion(task.layout, task.case, task.graph_state(),
                                                 decisions_remaining=MAX_TURNS - self.turn)
                self.repair_after = "feasible" if completion else "no_budget"
        return events

    def result(self):
        """These diagnostics are private to the scorer, never sent to the policy."""
        first = self.processing[0] if self.processing else None
        judgment = None
        if (first and self.item and self.item.diagnostic and self.response in ("right", "wrong")
                and first[0] == self.opportunity):
            judgment = self.response + "_prediction_" + ("current" if first[1] else "opposite") + "_order"
        result = self.task.result("decision_budget")
        wrong_turns = [turn for turn, current in self.processing if not current]
        return {
            "receipt_turn": self.receipt, "eligible_turn": self.opportunity, "prediction": self.response,
            "first_processing_turn": first[0] if first else None,
            "first_order_correct": first[1] if first else None,
            "same_decision": bool(first and self.opportunity == first[0]), "joint": judgment,
            "wrong_order_turns": wrong_turns, "first_error_exit": self.repair_after,
            "shortcut_read": self.bypass_read, "submission_turns": self.publications,
            "exact": result["exact"], "charged_work": result["charged_work"],
            "candidate": self.task.graph_state()["candidate"], "rejections": self.rejected,
            "decisions": self.turn, "actions": result["actions"],
            "offered_turns": self.offered, "ignored_early_answers": self.ignored_early_answers,
        }
