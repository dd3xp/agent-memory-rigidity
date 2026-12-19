"""Primary paired contrasts for the voluntary catalog trial. No model access."""
from collections import Counter, defaultdict
from statistics import mean

from .catalog_opportunity import first_decision
from .post_catalog_design import COHORTS, LEVELS, STUDY, WORLDS
from .repair import baseline

ARMS = ("facts", "procedure")


def score(world, prefix, branch):
    """Score only the actions that actually ran in the second decision."""
    suffix = branch["result"]
    events = suffix["trace"]
    cut = branch["second_end"] - len(prefix["trace"])
    if not 0 <= cut <= len(events):
        raise ValueError("Bad decision boundary")
    states = branch["states"]
    if (len(states) not in (1, 2) or states[0]["trace_position"] != len(prefix["trace"])
            or (len(states) == 1 and cut != len(events))
            or (len(states) == 2 and states[1]["trace_position"] != branch["second_end"])):
        raise ValueError("Decision count or positions disagree")
    category = first_decision(world, events[:cut])
    immediate = int(category.endswith("_published"))
    if (immediate != branch["immediate"] or immediate and (len(states) != 1 or not suffix["exact"])
            or suffix["charged_work"] != prefix["charged_work"] + suffix["additional_work"]):
        raise ValueError("Immediate outcome or work inconsistent")
    return {"class": category, "immediate": immediate, "exact": int(suffix["exact"]),
            "wrong": int(category.startswith("wrong_")), "no_operation": int(category == "no_operation"),
            "work": suffix["additional_work"]}


def extract(report):
    if report["study"] != STUDY:
        raise ValueError("Wrong study")
    rows, counts = [], Counter()
    expected = {(h, l, w) for h in range(1, COHORTS+1) for l in LEVELS for w in WORLDS}
    for e in report["episodes"]:
        key = e["cohort"], e["level"], e["world"]
        if key not in expected:
            raise ValueError("Repeated or unregistered task")
        expected.remove(key)
        gate = e["gate"]["gate"]
        counts[gate] += 1
        row = {"cohort": key[0], "level": key[1], "world": key[2], "gate": gate,
               "first_slot": e["first_slot"], "note_available": e["memory_available"],
               "baseline_exact": int(baseline(e)["exact"]), "baseline_work": baseline(e)["charged_work"]}
        branches = e["continuations"]
        if gate == "eligible":
            if set(branches) != set(ARMS):
                raise ValueError("Selected task without two decisions")
            row.update({arm: score(key[2], e["prefix"], branches[arm]) for arm in ARMS})
        elif set(branches) - {"facts"}:
            raise ValueError("Extra treatment")
        rows.append(row)
    if expected or counts["eligible"] != report["eligible_pairs"]:
        raise ValueError("Incomplete sample or gate counts")
    return rows


def sharp_null(groups):
    """Exact two-sided test of no effect at any call. Each world has its own fair bit."""
    if not groups:
        return None
    weights = []
    for levels in groups:
        if not 1 <= len(levels) <= 4:
            raise ValueError("Expected 1 to 4 common levels")
        for stable, changed in levels:
            if stable not in (-1, 0, 1) or changed not in (-1, 0, 1):
                raise ValueError("Binary outcome required")
            weights.extend(d * (12 // len(levels)) for d in (stable, -changed) if d)
    total = sum(weights)
    distribution = Counter({0: 1})
    for weight in weights:
        new = Counter()
        for subtotal, count in distribution.items():
            new[subtotal + weight] += count
            new[subtotal - weight] += count
        distribution = new
    extreme = sum(n for t, n in distribution.items() if abs(t) >= abs(total))
    permutations = 1 << len(weights)
    return {"weighted_sum": total, "denominator": 12 * len(groups), "discordant_rule_pairs": len(weights),
            "extreme": extreme, "permutations": permutations, "p_two_sided": extreme / permutations}


def contrast(rows, field="immediate"):
    """Positive means the note effect is higher under stable than changed rules."""
    cells = defaultdict(dict)
    all_eligible = Counter()
    for row in rows:
        if row["gate"] != "eligible":
            continue
        key, w = (row["cohort"], row["level"]), row["world"]
        if w in cells[key] or w not in WORLDS or not 1 <= key[0] <= COHORTS or key[1] not in LEVELS:
            raise ValueError("Unregistered or duplicated cell")
        x, y = (row[arm][field] for arm in ARMS)
        if x not in (0, 1) or y not in (0, 1):
            raise ValueError("Expected binary pair")
        cells[key][w] = (x, y)
        all_eligible[w] += 1
    histories, groups = [], []
    tables = {w: Counter() for w in WORLDS}
    for h in range(1, COHORTS + 1):
        common = [l for l in LEVELS if len(cells.get((h, l), {})) == 2]
        levels = []
        for l in common:
            c = cells[h, l]
            for w, (x, y) in c.items():
                tables[w][f"{x}{y}"] += 1
            levels.append(tuple(c[w][1] - c[w][0] for w in ("stable", "changed")))
        means = {w: mean(d[i] for d in levels) if levels else None for i, w in enumerate(("stable", "changed"))}
        delta = mean(s - c for s, c in levels) if levels else None
        histories.append({"cohort": h, "common_levels": common, **means, "contrast": delta})
        if levels:
            groups.append(levels)
    included = [h for h in histories if h["common_levels"]]
    deltas = [h["contrast"] for h in included]
    omit = [mean(deltas[:i] + deltas[i+1:]) for i in range(len(deltas))] if len(deltas) > 1 else []
    return {
        "field": field, "all_eligible": dict(all_eligible), "histories": len(groups), "by_history": histories,
        "common_strata": sum(map(len, groups)), "paired_tables_facts_then_note": tables,
        "history_mean": {k: mean(h[k] for h in included) if included else None
                         for k in ("stable", "changed", "contrast")},
        "stratum_weighted": mean(a - b for group in groups for a, b in group) if groups else None,
        "positive_zero_negative": [sum(d > 0 for d in deltas), deltas.count(0), sum(d < 0 for d in deltas)],
        "leave_one_history_out": [min(omit), max(omit)] if omit else None,
        "sharp_null": sharp_null(groups) if field == "immediate" else None,
    }
