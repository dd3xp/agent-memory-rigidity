"""Aggregate-only reproductions for the original v64 allocation.

The caller authenticates the original decisions before using this module.
No writer labels, text, per-job rows, request records or usage are exported.
"""

from collections import Counter
from itertools import combinations_with_replacement

from research.build_reuse import canonical
from . import openness47_design as design
from . import awm64_exposure as exposure
from .awm64_blocks import block_summary, primary_blocks
from .awm64_design import ARMS, MODELS, STUDY
from .awm64_missing import panel_bounds
from .awm64_score import indexed, main_score
from .awm64_transitions import price_response
from .openness47_score import sign_check, verify


METHODS = ARMS[1:]
TYPES = tuple(combinations_with_replacement((0, 1, 2), 3))


def _check(condition):
    if not condition:
        raise ValueError("Inconsistent v64 aggregate")


def _expand(histogram, values):
    _check(len(histogram) == len(values))
    _check(all(type(n) is int and 0 <= n <= 32 for n in histogram))
    _check(sum(histogram) <= 32)
    return [v for v, n in zip(values, histogram, strict=True) for _ in range(n)]


def _histograms(groups, report):
    """Whole-history contributions and anonymous split sizes suffice for the references."""
    changes = {a: Counter() for a in METHODS}
    shapes, coherence = Counter(), Counter()
    for g, history, cells in indexed(groups, report):
        old = design.display(design.A, g["names"])
        counts = Counter()
        splits, choices = [], []
        for width in design.WIDTHS[1:]:
            job = cells[width, True]
            for a in ARMS:
                counts[a] += job[a]["plan"] == old
            # A unanimous row contributes zero to both reference statistics.
            choices.append([int(job[a]["plan"] == old) for a in METHODS])
            splits.append(sum(choices[-1]) % 3)
        for a in METHODS:
            changes[a][counts[a]-counts["facts"]] += 1
        if all(history["notes"][a] is not None for a in METHODS):
            shapes[tuple(sorted(splits))] += 1
            visits = [sum(column) for column in zip(*choices, strict=True)]
            # Independent identity for pairwise centered dot products.
            norm = sum((3*x-sum(visits))**2 for x in visits)
            _check(norm % 6 == 0)
            coherence[norm//6 - sum(k != 0 for k in splits)] += 1
    return dict(net_histograms={a: [c[i] for i in range(-3, 4)] for a, c in changes.items()},
                coherence_histogram=[coherence[k] for k in range(-3, 7)],
                split_histogram=[shapes[k] for k in TYPES])


def _prices(groups, report):
    """Partition actual game costs. Submitted but unfulfilled work may still cost money."""
    result = {}
    for g, _, cells in indexed(groups, report):
        for (w, changed), responses in cells.items():
            band = f"{w}-" + ("changed" if changed else "stable")
            job = design.task(g, item=dict(width=w, changed=changed))
            actions = {a: verify(responses[a], job) for a in ARMS}
            for arm in METHODS:
                bills = result.setdefault(band, {}).setdefault(arm, [0, 0, 0, 0, 0, 0])
                both = actions["facts"]["delivered"] and actions[arm]["delivered"]
                for i, a in enumerate(("facts", arm)):
                    row = actions[a]
                    offset = 0 if both else 2 if row["delivered"] else 4
                    bills[offset+i] += row["price"]
    return result


def _check_prices(data):
    tables = data["scientific"]["assigned"]
    multi = tables["changed_multi"]
    cells = tables["cells"]
    _check(set(data["game_bills"]) == set(cells))
    for label, cell in cells.items():
        _check(cell["n"] == 32)
        f = cell["totals"]["facts"]
        for arm in METHODS:
            m = cell["totals"][arm]
            pair = cell["versus_facts"][arm]
            both_f, both_m, only_f, only_m, lost_f, lost_m = data["game_bills"][label][arm]
            _check(f["price"] == both_f + only_f + lost_f and m["price"] == both_m + only_m + lost_m)
            _check(pair["excess"] == both_m - both_f)
            _check(m["old"] - f["old"] == pair["to_old"] - pair["from_old"])
            _check(pair["delivery_gain"] == m["delivered"] - f["delivered"])
            _check(max(0, f["delivered"]+m["delivered"]-32) <= pair["joint"]
                   <= min(f["delivered"], m["delivered"]))
    for arm in METHODS:
        parts = [cells[f"{w}-changed"]["versus_facts"][arm] for w in design.WIDTHS[1:]]
        total = multi["versus_facts"][arm]
        _check(total["n"] == 96 and all(sum(p[k] for p in parts) == v for k, v in total.items()))
        other = data["by_writer"][arm]
        direct = 12 * (total["optimal_to_old"] - total["old_to_optimal"])
        _check(direct == other["direct_bill_gap"] and direct + other["remaining_bill_gap"] == total["excess"])


def reproduce(data):
    """Use published counts alone. This verifies arithmetic, not archive provenance."""
    _check(data["complete"] is True and data["support"]["observed"] == 1024)
    _check(data["paired_inputs"] == dict(histories=32, price_pairs=512, volume_quartets=256))
    _check_prices(data)
    assigned = data["scientific"]["assigned"]
    for arm in METHODS:
        writers = _expand(data["net_histograms"][arm], range(-3, 4))
        _check(len(writers) == 32)
        block = block_summary(writers)
        _check(all(v == data["by_writer"][arm][k] for k, v in block.items()))
        freq = assigned["wide_minus_two"][arm]
        directions = dict(plus=sum(x > 0 for x in writers), minus=sum(x < 0 for x in writers),
                          tie=writers.count(0))
        _check(freq["net_by_writer"] == directions)
        net = data["support"]["versus_facts"][arm]["registered_net"]
        main = assigned["changed_multi"]["versus_facts"][arm]
        _check(net == block["net"] == main["to_old"] - main["from_old"])
    for name in ("assigned", "joint_memory", "v47_eligible"):
        panel = data["scientific"][name]
        for arm in METHODS:
            freq = panel["wide_minus_two"][arm]
            differences = _expand(freq["counts"], range(-2, 3))
            _check(len(differences) == panel["writers"])
            sign = sign_check(differences)
            _check(all(freq[k] == v for k, v in sign.items()
                       if k not in ("positive_support", "reverse_support")))
            totals = [panel["cells"][f"{w}-changed"]["totals"] for w in (2, 16)]
            low, high = [r[arm]["old"] - r["facts"]["old"] for r in totals]
            _check(sum(differences) == high-low)
    shapes = _expand(data["split_histogram"], TYPES)
    scores = _expand(data["coherence_histogram"], range(-3, 7))
    _check(len(scores) == len(shapes))
    eligible = data["exposure"]
    _check(len(shapes) == eligible["eligible_writers"] == data["scientific"]["joint_memory"]["writers"])
    stats = eligible["analysis"]
    if not shapes:
        _check(eligible["status"] == "no_support" and stats is None)
        return
    _check(eligible["status"] == "complete")
    _check(stats["coherence"]["statistic"] == sum(scores))
    _check(stats["omit_one_coherence"] == [sum(scores)-max(scores), sum(scores)-min(scores)])
    _check((stats["positive"], stats["negative"], stats["tied"]) ==
           (sum(x > 0 for x in scores), sum(x < 0 for x in scores), scores.count(0)))
    counts = data["scientific"]["joint_memory"]["changed_multi"]["totals"]
    _check(stats["old_counts"] == {a: counts[a]["old"] for a in METHODS})
    _check(stats["spread"]["statistic"] == exposure._spread(list(stats["old_counts"].values())))
    varying = [sum(k != 0 for k in s) for s in shapes]
    _check(stats["split_jobs"] == sum(varying))
    _check(stats["informative_pairs"] == sum(v*(v-1)//2 for v in varying))
    for key, dist in zip(("coherence", "spread"), exposure.distributions(shapes), strict=True):
        _check(stats[key] == exposure._reference(stats[key]["statistic"], dist))


def project(plan, reports, partitions, summaries, supplemental, *, synthetic):
    """Recompute the release, never copy arbitrary fields from a private receipt."""
    _check(type(synthetic) is bool)
    out = dict(study=STUDY, synthetic=synthetic, complete_batch=False, models={})
    for lane in ("main31", "main35"):
        groups, report = plan[lane], reports[lane]
        support = panel_bounds(groups, report["rows"], **partitions[lane])
        complete = lane == "main35"
        _check((support["observed"], support["unknown"], support["unopened"]) ==
               ((1024, 0, 0) if complete else (7, 1, 1016)))
        exposed = exposure.assess(groups, report, **partitions[lane])
        _check(canonical(dict(support=support, exposure=exposed)) == canonical(supplemental[lane]))
        summary = dict(support=support, complete=complete)
        if complete:
            summary.update(scientific=main_score(groups, report), price_response=price_response(groups, report),
                           by_writer=primary_blocks(groups, report),
                           paired_inputs=dict(histories=32, price_pairs=512, volume_quartets=256))
        _check(canonical(summary) == canonical(summaries[lane]))
        summary.update(exposure=exposed)
        if complete:
            summary.update(game_bills=_prices(groups, report), **_histograms(groups, report))
            reproduce(summary)
        else:
            _check(exposed["analysis"] is None and exposed["status"] == "interrupted")
            _check(all(x["registered_net"] is None for x in support["versus_facts"].values()))
        out["models"][MODELS[lane]] = summary
    return out
