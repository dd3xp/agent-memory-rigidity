"""Check the visible first-workspace policy on disk and against the state graph."""

from dataclasses import dataclass
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from rigidity_benchmark.common34_examples import rebind
from rigidity_benchmark.diversity_state import environment, presentation, sites
from rigidity_benchmark.rebuild_state import EmptyGraph, measure, products
from rigidity_benchmark.split_release import PAIRS, STREAMS, build
from .acquisition_roles import require
from .cue_policies import Pair, Screen


@dataclass(frozen=True)
class Execution:
    commands: tuple[str, ...]
    costs: tuple[int, ...]
    delivered: bool
    catalog: int

    @property
    def work(self):
        return self.catalog + sum(self.costs)


@dataclass(frozen=True)
class Certificate:
    views: Pair
    operands: Pair
    requested: Pair
    options: dict[Pair, Execution]

    def screen(self, successes):
        return Screen(self.views, self.operands, self.requested, successes)


def certify(group, item):
    """Score all four argument pairs, before and independently of the cue policies."""
    old, target = PAIRS[item["reference"]], PAIRS[item["target"]]
    setup = group["menu_seed"], item["width"], item["rotation"]
    with TemporaryDirectory() as name:
        root = Path(name)
        base = build(root / "base", group["heldout"], setup[0], "distinct", 4, target)
        task = environment(root / "files", base, target, *setup)
        # Locally build the common visible portion with an empty bank and no note.
        # No transport, decoding, or model. Keep only the two alphabets and current menu.
        visible = presentation(task, item["slot"], [], None).content
        rules, catalog = visible["rules"], visible["current_catalog"]
        labels = tuple(catalog["current_view_contract"][side] for side in STREAMS)
        names = tuple(rules["views"])
        legal = re.findall(r"\b[a-z]+_then_[a-z]+\b", rules["final"])
        operands = tuple(dict.fromkeys(legal))
        menu = catalog["verified_workspaces"]
        graph = EmptyGraph(sites(*setup), old, item["goal"])
        try:
            hashes = products(task, old)
            alt, = (k for k, v in graph.menu.items() if v[2] == "alternative")
            options = {}
            for pair in PAIRS:
                commands = rebind(menu, pair)
                outcome = graph.evaluate("execute", commands)
                require(outcome == measure(task, old, alt, "execute", commands, hashes),
                        "File and graph mismatch")
                require(outcome["submitted"] is not None and outcome["delivered"] == (pair == target)
                        and len(outcome["path"]) == len(commands) == 4, "Unresolved publication")
                run = Execution(tuple(commands), tuple(p["cost"] for p in outcome["path"]),
                                outcome["delivered"], task.catalog_bytes)
                require(run.catalog == 768 and run.work == 13056, "Changed first-workspace cost")
                options[pair] = run
            return Certificate(names, operands, labels, options)
        finally:
            graph.distance.cache_clear()
