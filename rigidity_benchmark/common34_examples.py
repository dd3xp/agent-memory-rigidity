"""Post-study controls on v34. Can demonstrations solve every fresh job?

Only the harness has the task generator and scoring key. The two lookup rules
receive categorical view names, successful finite actions, and the public menu.
Neither rule sees the view-to-operation mapping, product hashes, or a workflow.
"""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from .common34_public import restore
from .diversity_state import environment, sites
from .rebuild_state import EmptyGraph, measure, products
from .runner import load, save
from .selective_graph import METHODS
from .split_release import CONTRACTS, PAIRS, STREAMS, build


@dataclass(frozen=True)
class Example:
    slot: str
    views: tuple
    actions: tuple

    @property
    def arguments(self):
        method, first, second = self.actions[-2].split()
        if self.actions[-1] != "publish" or method not in METHODS:
            raise ValueError("Not an executed publication")
        return first, second


def lookup(examples, current, separate):
    """Use the earliest successful demonstration. Abstain if a required value is absent."""
    if not separate:
        return next((x.arguments for x in examples if x.views == current), None)
    chosen = []
    for side in range(2):
        sample = next((x for x in examples if x.views[side] == current[side]), None)
        if sample is None:
            return None
        chosen.append(sample.arguments[side])
    return tuple(chosen)


def rebind(menu, args):
    """Discard old file names. Take the first available workspace and its advertised command."""
    if args is None:
        return None
    site = menu[0]
    return [*("read "+name for name in site["artifacts"]),
            " ".join((site["kind"], *args)), "publish"]


def observations(plan, lessons, outcomes):
    records = {}
    for a, b in zip(lessons, outcomes, strict=True):
        owner = b["owner"]
        if b["slot"] != a["slot"] or a["slot"] in records:
            raise ValueError("Duplicated or misaligned lesson")
        if b["outcome"] == "delivered":
            orders = plan["acquisition"][owner-1]["lesson"]["orders"]
            record = Example(a["slot"], tuple(CONTRACTS[key] for key in orders), tuple(a["executed"]))
            if record.arguments != tuple(orders):
                raise ValueError("Command disagrees with the successful contract")
            records[a["slot"]] = (owner, record)
    return records


def ablate(bank, current):
    """Suppress any subset of the four distinct successful contract types together with repeats."""
    groups = sorted(set(x.views for x in bank))
    if len(groups) != 4:
        raise ValueError("Expected full coverage")
    out = Counter()
    for mask in range(16):
        subset = [x for x in bank if mask & (1 << groups.index(x.views))]
        a = lookup(subset, current, False)
        b = lookup(subset, current, True)
        if a is not None and a != b:
            raise ValueError("Lookup disagreement")
        out["exact" if a is not None else "parts_only" if b is not None else "insufficient"] += 1
    return dict(out)


def observe(task, graph, old, bank):
    current = tuple(task.catalog["current_view_contract"][s] for s in STREAMS)
    menu = task.catalog["verified_workspaces"]
    exact = [x for x in bank if x.views == current]
    unseen = [x for x in bank if x.views != current]
    if not exact or lookup(unseen, current, False) is not None:
        raise ValueError("Failed whole-example control")
    hashes = products(task, old)
    alt, = (k for k, v in graph.menu.items() if v[2] == "alternative")
    copy = list(exact[0].actions)
    args = lookup(bank, current, False)
    composed = lookup(unseen, current, True)
    if composed != args:
        raise ValueError("Missing partial examples")
    cases = dict(verbatim=copy, exact=rebind(menu, args), parts_only=rebind(menu, composed),
                 swapped_arguments=rebind(menu, tuple(reversed(args))))
    trials = {}
    for kind, actions in cases.items():
        outcome = graph.evaluate("execute", actions)
        if outcome != measure(task, old, alt, "execute", actions, hashes):
            raise ValueError("File and graph discrepancy")
        trials[kind] = dict(actions=actions, executed=len(outcome["path"]), success=outcome["delivered"],
                            submitted=outcome["submitted"] is not None, work=768+outcome["work"])
    if (trials["verbatim"]["executed"] != 1 or trials["verbatim"]["work"] != 768
            or trials["parts_only"] != trials["exact"] or not trials["exact"]["success"]
            or trials["exact"]["work"] != 13056 or not trials["swapped_arguments"]["submitted"]
            or trials["swapped_arguments"]["success"] != (current[0] == current[1])):
        raise ValueError("Unexpected control outcome")
    parts = [next(x.slot for x in unseen if x.views[i] == current[i]) for i in range(2)]
    if len(set(parts)) != 2:
        raise ValueError("Whole-pair witness entered the split lookup")
    return dict(exact_slots=[x.slot for x in exact], partial_slots=parts, subsets=ablate(bank, current),
                actions=trials)


def analyze(source):
    plan = load(source/"plan.json")
    public = load(source/"actions.json")
    transfers, scores, outcomes = restore(plan, public, load(source/"model-decisions.json"))
    lessons = observations(plan, public["lessons"], outcomes)
    records, support, command_counts = [], Counter(), Counter()
    equal_plans = []
    with TemporaryDirectory() as tmp:
        for s in scores["scenes"]:
            p = plan["schedule"][s["block"]-1]
            bank = [x for owner in p["sources"] for h, x in lessons.values() if h == owner]
            seed = p["menu_seed"]
            folder = Path(tmp)/str(s["scene"])
            old, target = PAIRS[s["reference"]], PAIRS[s["target"]]
            setup = seed, s["width"], s["rotation"]
            ref = build(folder/"base", p["heldout"], seed, "distinct", 4, target)
            task = environment(folder/"files", ref, target, *setup)
            graph = EmptyGraph(sites(*setup), old, s["goal"])
            record = observe(task, graph, old, bank)
            graph.distance.cache_clear()
            support.update(record["subsets"])
            for trial in transfers:
                if trial["scene"] != s["scene"] or not trial["commands"]:
                    continue
                if trial["commands"] == record["actions"]["exact"]["actions"]:
                    command_counts[trial["arm"]] += 1
                # Unexecuted suffixes are never assigned an observed product.
                for x in bank:
                    if tuple(trial["commands"]) == x.actions:
                        equal_plans.append(dict(history=x.slot, transfer=trial["slot"],
                                                historical_steps=len(x.actions),
                                                executed_steps=len(trial["outcome"]["path"]),
                                                submitted=trial["outcome"]["submitted"] is not None))
            records.append(dict(scene=s["scene"], block=s["block"], target=s["target"],
                                width=s["width"], successful_examples=len(bank), **record))
    counts = {k: sum(r["actions"][k]["success"] for r in records)
              for k in ("verbatim", "exact", "parts_only", "swapped_arguments")}
    return dict(study=plan["study"], model_calls=0, post_hoc=True, observed_agent_decisions=False,
                successful_examples=len(lessons), scenes=len(records), physical_paths=4*len(records),
                support=dict(support), success=counts,
                exact_multiplicity=dict(Counter(str(len(r["exact_slots"])) for r in records)),
                decoded_history_matches=equal_plans, first_menu_policy_matches=dict(command_counts), records=records)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, analyze(args.source))
