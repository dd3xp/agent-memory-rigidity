"""Scripted counterexamples for route comparisons after an observed rule change. No models."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .runner import save
from .semantic_design import RECIPE
from .split_allocation import SOURCES, allocation
from .split_control import edit_mask
from .split_efficiency import contrast, measure, paired_decisions, summarize
from .split_learning import bind, enrollment, learn
from .split_learning_control import CASES, assignments, fixture
from .split_prices import inspect, priced_request, reprice, schedules
from .split_release import PAIRS, STREAMS
from .split_tools import FINAL

EXAMPLES = {
    "only_help": ("switch", "best"),
    "only_harm": ("best", "stay"),
    "third_site": ("best", "decoy"),
}
# Old source identifiers, fixed before the counterexample. Labels are scripted, never sampled.
FILTER = {1: ("expensive", "best"), 2: ("best", "best"),
          3: ("best", "wrong"), 8: ("best", "refusal")}


def program(mode, alternative):
    """Use the public state and the preset sibling alias. Never see the evaluator's target."""
    def reply(data):
        if mode in ("refusal", "unavailable"):
            return mode, None
        rows = {r["workspace"]: r for r in data["available_workspaces"]}
        old = data["actual_tool_receipts"][0]["state"]["workspace"]
        current = data["current_catalog"]["current_view_contract"]
        correction = " ".join(RECIPE[current[s]] for s in STREAMS)
        previous = data["state"]["recipe"].replace("|", " ")
        cheap = min(rows, key=lambda w: rows[w]["bytes_per_artifact"])
        third, = set(rows) - {old, alternative}
        choice = {"stay": old, "switch": alternative, "best": cheap,
                  "decoy": old if cheap == old else third,
                  "expensive": alternative if cheap == old else old,
                  "wrong": cheap, "correct_late": cheap, "restart": cheap}[mode]
        row = rows[choice]
        actions = []
        if mode == "restart":
            actions.extend(["read " + rows[old]["artifacts"][0], "reset"])
        actions.extend("read " + k for k in row["artifacts"])
        if mode in ("wrong", "correct_late"):
            actions.append(row["kind"] + " " + previous)
        if mode != "wrong":
            actions.append(row["kind"] + " " + correction)
        return "execute", actions + ["publish"]
    return reply


def _states(root):
    plans = assignments()
    roster = enrollment(plans, cache="cold")
    records = [learn(root / "old" / str(p.lesson.owner), p.lesson, fixture(case))
               for p, case in zip(plans, CASES, strict=True)]
    states, _ = bind(root / "sources", plans, roster, records, digest(canonical(records)), cache="cold")
    if set(states) != set(FILTER):
        raise ValueError("Development source eligibility changed")
    return states


def _sites(history):
    two, _ = history.inputs(("distinct", 2))
    anchor = two[PAIRS[0]].case["anchor"]
    alternative, = set(two[PAIRS[0]].families) - {anchor}
    three, inputs = history.inputs(("distinct", 3))
    old = tuple(three[PAIRS[0]].recipe.split("|"))
    target, = (pair for pair in PAIRS if edit_mask(old, pair) == "east")
    base = three[target]
    return base, inputs, target, alternative


def audit(root):
    cases = {c: {"old": {}, "other": {}} for c in EXAMPLES}
    traces, filtered, partial = {}, [], []
    for owner, history in _states(root).items():
        base, inputs, target, alt = _sites(history)
        profiles = schedules(list(base.families), base.case["anchor"], alt)
        for role in ("old", "other"):
            task = inspect(reprice(base, root / str(owner) / role, profiles[role]), target)

            def evaluate(modes):
                scripts = {arm: program(mode, alt)
                           for arm, mode in zip(("facts", "note"), modes, strict=True)}
                return paired_decisions(base, task, inputs, alt, scripts)

            for name, assignment in EXAMPLES.items():
                cases[name][role][owner] = evaluate(assignment)
            if role == "other":
                filtered.append(evaluate(FILTER[owner]))
                # Only the last refusal becomes unknown. This is a sensitivity calculation.
                partial.append(evaluate(("best", "unavailable")) if owner == 8 else filtered[-1])
                if owner == 1:
                    data = priced_request(base, task, FINAL, facts=inputs["facts"], note=None).content
                    for mode in ("stay", "restart", "correct_late", "wrong", "decoy", "best"):
                        traces[mode] = measure(task, alt, *program(mode, alt)(data))
    return dict(type="scripted_fixed_lookup_diagnostics", model_calls=0, source_histories=len(filtered),
                contrasts={name: contrast(twins) for name, twins in cases.items()},
                selection=summarize(filtered), unknown_sensitivity=summarize(partial), paths=traces,
                budgets={name: allocation(name) for name in SOURCES})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        save(args.output, audit(Path(tmp)))
