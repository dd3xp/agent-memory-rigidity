"""Audit named orders, execution and publication in the v26–v33 releases.

Read the same finite batches as order_fields. No repair, regrading, completion
of truncated commands, or model calls. Output contains only aggregate counts.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from . import order_fields as fields
from .runner import load
from .selective_graph import METHODS
from .split_release import PAIRS

ROOT = Path("research/benchmark-results")
CHECKS = Path("identification-controls")


@dataclass(frozen=True)
class Trace:
    """Operand pairs use target-relative coordinates. Empty is distinct from invalid."""
    terminal: str
    orders: tuple
    suffix: bool
    execution: str
    publication: str
    delivered: bool
    rejected_at_start: bool

    @property
    def rebuilt(self):
        return self.publication == "fresh"

    @property
    def made(self):
        return self.execution == "materialized"

    @property
    def known(self):
        return self.terminal == "execute"


def trace(batch, outcome, target, staged):
    """Follow the same, last written operation through the actual graph prefix.

    A successful read or reset discards an earlier product. Only a publish
    immediately after a materialization can therefore submit a fresh product.
    Prior graph replay validates every command and its corresponding edge.
    """
    terminal = batch["terminal"]
    commands = batch["commands"]
    path = outcome["path"]
    if (terminal not in ("execute", "invalid", "output_limit", "refusal")
            or (terminal == "execute") != (commands is not None)):
        raise ValueError("Unresolved action list")
    commands = commands or []
    if len(path) > len(commands) or any(
        edge["action"] != cmd.split()[0] for edge, cmd in zip(path, commands)
    ):
        raise ValueError("Graph prefix mismatch")
    indices, orders = [], []
    for i, command in enumerate(commands):
        method, *args = command.split()
        if method in METHODS:
            indices.append(i)
            orders.append(PAIRS.index(tuple(args)) ^ target)
    suffix = False
    if not indices:
        execution = "no_method" if terminal == "execute" else "unobserved"
    else:
        i = indices[-1]
        suffix = i == len(commands) - 2 and commands[-1] == "publish"
        execution = path[i]["status"] if i < len(path) else "stopped_earlier"
        if execution not in ("materialized", "rejected", "stopped_earlier"):
            raise ValueError("Unexpected method status")
    publication = "not_reached"
    if path and path[-1]["action"] == "publish":
        if len(path) != len(commands):
            raise ValueError("Unexpected suffix after publish")
        if suffix and execution == "materialized":
            publication = "fresh"
        elif staged and len(path) == 1:
            publication = "direct"
        else:
            publication = "empty"
    if outcome["delivered"] and publication not in ("fresh", "direct"):
        raise ValueError("Delivery needs a product")
    if (suffix and execution == "materialized") != (publication == "fresh"):
        raise ValueError("Materialized terminal suffix must reach publication")
    return Trace(terminal, tuple(orders), suffix, execution, publication, outcome["delivered"],
                 execution == "rejected" and indices[0] == indices[-1] == 0)


def inventory(rows):
    """All settled decisions, or all decisions used by the primary contrast."""
    return dict(
        n=len(rows), terminals=dict(Counter(r.terminal for r in rows)),
        method_counts=dict(Counter(str(len(r.orders)) for r in rows if r.known)),
        multiple_orders=sum(len(set(r.orders)) > 1 for r in rows),
        last_method=dict(Counter(r.execution for r in rows)),
        explicit_suffix=sum(r.suffix for r in rows),
        publish=dict(Counter(r.publication for r in rows)),
        fresh_accepted=sum(r.rebuilt and r.delivered for r in rows),
        fresh_rejected=sum(r.rebuilt and not r.delivered for r in rows),
        direct_accepted=sum(r.publication == "direct" and r.delivered for r in rows),
        delivered=sum(r.delivered for r in rows),
    )


def score(row, weights):
    """Link each observable stage to its original signed cell contribution."""
    if not row.known:
        return dict(named=None, suffix=None, made=0, submitted=0, accepted=0)
    value = weights.get(row.orders[-1], 0) if row.orders else 0
    return dict(named=value, suffix=value if row.suffix else 0,
                made=value if row.made else 0, submitted=value if row.rebuilt else 0,
                accepted=value if row.rebuilt and row.delivered else 0)


def alternatives(row, weights, any_named):
    """Unobserved syntax could lack a method or name any legal order."""
    if not row.known:
        return {0, *weights.values()}
    orders = row.orders if any_named else row.orders[-1:]
    return {weights.get(i, 0) for i in orders} or {0}


def signs(values):
    counts = Counter(values)
    return {str(k): counts[k] for k in sorted(counts)}


def departures(rows):
    """Count retained, lost and offsetting signed contributions, including zeros."""
    observations = [(r, score(r, w)) for r, w in rows]
    summary = {}
    for predicate in ("named", "suffix", "made", "submitted", "accepted"):
        known = [s[predicate] for _, s in observations if s[predicate] is not None]
        summary[predicate] = dict(available=len(known), signed_counts=signs(known),
                                  known_sum=sum(known))
    for reason in ("stopped_earlier", "rejected"):
        summary[reason] = signs(s["named"] for r, s in observations if r.execution == reason)
    summary["made_without_submission"] = signs(
        s["named"] for r, s in observations if r.made and not r.rebuilt
    )
    removed = sum(s["named"] for r, s in observations if r.known and not r.rebuilt)
    if removed != summary["named"]["known_sum"] - summary["submitted"]["known_sum"]:
        raise ValueError("Transition identity failed")
    return summary


def contrast(units, entry):
    rows = [item for group in units.values() for item in group]
    expected = 4 if entry["study"].startswith("release-v32-") else 2
    if len(units) != entry["units"] or any(len(g) != expected for g in units.values()):
        raise ValueError("Changed assignment unit")
    full, linked = [], Counter()
    comparable = []
    comparable_sums = Counter()
    for group in units.values():
        scores = [score(r, w) for r, w in group]
        observed = sum(s["submitted"] for s in scores)
        full.append(observed)
        if all(s["named"] is not None for s in scores):
            for scores_in_row in scores:
                comparable_sums.update(scores_in_row)
            earlier = sum(s["named"] for s in scores)
            linked[f"{earlier} to {observed}"] += 1
            comparable.append((earlier, observed))
    if sum(full) != entry["net"] or str(fields.swaps(full)) != entry["two_sided_p"]:
        raise ValueError("Published contrast or paired test changed")
    support = {name: fields.combine(alternatives(r, w, mode) for r, w in rows)
               for mode, name in enumerate(("last_named", "any_named"))}
    return dict(
        coverage=inventory([r for r, _ in rows]),
        scores=departures(rows), syntax_support=support, published_units=signs(full),
        fully_observed_units=dict(
            n=len(comparable), transitions=dict(linked),
            stage_sums=dict(comparable_sums),
            changed=sum(a != b for a, b in comparable), reversed=sum(a*b < 0 for a, b in comparable),
        ),
    )


def v33_pairs(pairs):
    """Check disappearance of a submitted J without calling a repair probe."""
    counts = Counter()
    for pair in pairs.values():
        if set(pair) != {False, True}:
            raise ValueError("Incomplete v33 matched pair")
        facts, plus = pair[False], pair[True]
        before, after = [score(r, w) for r, w in (facts, plus)]
        if before["submitted"] and not after["submitted"]:
            counts["lost_submission"] += 1
            if after["named"] and plus[0].execution == "rejected":
                counts["still_named_but_rejected"] += 1
                if plus[0].rejected_at_start and plus[0].suffix:
                    counts["same_order_first_step_rejected_before_publish"] += 1
        elif after["submitted"] and not before["submitted"]:
            counts["new_submission"] += 1
            if before["named"] is None:
                counts["prior_syntax_unobserved"] += 1
            elif before["named"]:
                counts["already_named"] += 1
            else:
                counts["prior_list_did_not_name_it_last"] += 1
        elif before["submitted"] and after["submitted"]:
            counts["both_submitted"] += 1
        else:
            counts["neither_submitted"] += 1
    return dict(counts)


def analyze(folder, v, entry):
    plan = load(folder / "plan.json")
    actions = load(folder / "actions.json")
    paths = load(folder / "analysis/paths.json")
    qualified = {a["owner"] for a in actions["enrolled"] if a["staged"]}
    batches = {a["slot"]: a for a in actions["decisions"]}
    proof = {w["slot"]: w["observed"] for w in entry["witnesses"]}
    all_rows, units, arms = [], defaultdict(list), defaultdict(list)
    pairs = defaultdict(dict)
    for group in plan["schedule"]:
        if v == 30 and not set(group["sources"]) <= qualified:
            continue
        for row in group["sequence"]:
            slot = row["slot"]
            _, target = fields.graph_of(v, plan, group, row)
            r = trace(batches[slot], paths[slot], target, staged=v >= 29)
            if r.rebuilt != (slot in proof) or (r.rebuilt and r.orders[-1] != proof[slot]):
                raise ValueError("Rebuilt product disagrees with released witness")
            all_rows.append(r)
            arms[row["arm"]].append(r)
            if v == 29:
                continue
            term = fields.term(v, group["owner"], row)
            if term is None:
                continue
            key, weights = term
            units[key].append((r, weights))
            if v == 33:
                augmented = row["augmented"]
                if augmented in pairs[key]:
                    raise ValueError("Duplicate v33 display")
                pairs[key][augmented] = (r, weights)
    if len(all_rows) != entry["decisions"]:
        raise ValueError("Unexpected enrollment")
    result = dict(all_decisions=inventory(all_rows),
                  by_arm={k: inventory(a) for k, a in arms.items()},
                  registered={k: entry[k] for k in ("net", "denominator", "units", "two_sided_p")})
    if v == 29:
        # fields.synthesize already recomputed the original joint endpoint.
        result["joint_work_and_delivery"] = True
    else:
        result["order_contrast"] = contrast(units, entry)
    if v == 33:
        result["stale_product_pairs"] = v33_pairs(pairs)
    return result


def synthesize(root=ROOT):
    evidence = fields.synthesize(root)
    if evidence != load(root / CHECKS / "order-fields/evidence.json"):
        raise ValueError("Released graph reconstruction changed")
    studies = {k: analyze(root / e["study"], int(k), e) for k, e in evidence["studies"].items()}
    return dict(model_calls=0, post_hoc=True, studies=studies)


if __name__ == "__main__":
    if synthesize() != load(ROOT / CHECKS / "order-stages/stages.json"):
        raise SystemExit("Stage audit mismatch")
    print("verified eight released studies")
