"""Matched comparisons of single-carrier exposure after a voluntary lookup."""
from collections import Counter, defaultdict
from statistics import mean

from .post_catalog_score import score, sharp_null
from .source_design import ARMS, BLOCKS, LEVELS, PHYSICAL, STUDY, schedule
from .source_trial import baseline


def extract(report):
    if report["study"] != STUDY:
        raise ValueError("Wrong study")
    rows = []
    for e, job in zip(report["episodes"], schedule(), strict=True):
        if any(e[k] != v for k, v in job.items()):
            raise ValueError("Wrong task or presentation order")
        branches = e["continuations"]
        gate = e["gate"]["gate"]
        r = job | dict(gate=gate, baseline_exact=int(baseline(e)["exact"]),
                       baseline_work=baseline(e)["charged_work"], prefix_work=e["prefix"]["charged_work"])
        if gate == "eligible":
            if e["gate"]["order"] != job["permutation"] or set(branches) != set(ARMS):
                raise ValueError("Incomplete comparison")
            for arm in ARMS:
                r[arm] = score(e["world"], e["prefix"], branches[arm])
        elif set(branches) - {"bare"}:
            raise ValueError("Unqualified treatment")
        rows.append(r)
    if sum(r["gate"] == "eligible" for r in rows) != report["eligible_states"]:
        raise ValueError("Eligibility count differs")
    return rows


def support(rows):
    grid = defaultdict(dict)
    for row in rows:
        key = row["block"], row["level"]
        cur = row["current"]
        if (not 1 <= key[0] <= BLOCKS or key[1] not in LEVELS or cur not in PHYSICAL or cur in grid[key]):
            raise ValueError("Unknown or duplicated gate")
        grid[key][cur] = row
    return {k: pair for k, pair in sorted(grid.items())
            if len(pair) == 2 and all(r["gate"] == "eligible" for r in pair.values())}


def arm_for(current, carrier, aligned):
    if carrier not in ("trace", "note") or current not in PHYSICAL:
        raise ValueError("Invalid source")
    return carrier + "_" + (current if aligned else ("B" if current == "A" else "A"))


def difference(row, carrier, aligned, field):
    return row[arm_for(row["current"], carrier, aligned)][field] - row["bare"][field]


def transition(bare, exposed):
    def label(x):
        if x["no_operation"]:
            return "absent"
        return "wrong" if x["wrong"] else "correct"

    return label(bare) + "_to_" + label(exposed)


def contrast(rows):
    """Each matched gate contributes two current rules, each block has equal weight."""
    pairs = support(rows)
    groups = defaultdict(list)
    counts = {c: Counter() for c in PHYSICAL}
    for (b, _), pair in pairs.items():
        a, d = (difference(pair[c], "note", False, "wrong") for c in PHYSICAL)
        groups[b].append((a, d))
        for c, r in pair.items():
            old, aligned = (r[arm_for(c, "note", same)] for same in (False, True))
            counts[c].update([transition(r["bare"], old)])
            counts[c].update(bare_wrong=r["bare"]["wrong"], aligned_wrong=aligned["wrong"],
                             opposite_wrong=old["wrong"])
    # sharp_null computes x-y. Negating the second component yields x+y.
    # Averaging the two rules doubles its original denominator.
    reference = sharp_null([[(a, -d) for a, d in v] for v in groups.values()])
    if reference:
        reference["denominator"] *= 2
    blocks = [{"block": b, "levels": len(v), "effect": mean((a+d)/2 for a, d in v)}
              for b, v in groups.items()]
    effects = [s["effect"] for s in blocks]
    deleted = [mean(effects[:i]+effects[i+1:]) for i in range(len(effects)) if len(effects) > 1]
    passed = bool(pairs) and all(x["opposite_wrong"] > max(x["bare_wrong"], x["aligned_wrong"])
                                 and x["correct_to_wrong"] > x["wrong_to_correct"] for x in counts.values())
    return dict(pairs=len(pairs), blocks=len(groups), directions={c: dict(x) for c, x in counts.items()},
                descriptive_bidirectional_shift=passed, by_block=blocks,
                effect=mean(effects) if effects else None, sharp_null=reference,
                pair_weighted=mean((a+d)/2 for v in groups.values() for a, d in v) if pairs else None,
                leave_one_block_out=[min(deleted), max(deleted)] if deleted else None)


def openness(rows):
    pairs = support(rows)
    whole = [b for b in range(1, BLOCKS+1) if all((b, l) in pairs for l in LEVELS)]
    effects = {}
    for c in PHYSICAL:
        for carrier in ("note", "trace"):
            for same in (True, False):
                values = [mean(difference(pairs[b, l][c], carrier, same, "exact") for b in whole)
                          if whole else None for l in LEVELS]
                low = mean(values[:2]) if whole else None
                high = mean(values[2:]) if whole else None
                effects[arm_for(c, carrier, same)+"_on_"+c] = dict(
                    aligned=same, levels=values, low=low, high=high,
                    upper_minus_lower=high-low if whole else None, crossover=low > 0 > high if whole else None)
    return dict(complete_blocks=whole, delivery_effects=effects)
