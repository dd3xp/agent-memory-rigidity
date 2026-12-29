"""Post hoc v67 check. Public outputs contain only marginal histograms."""
from collections import Counter
from itertools import product

from .rollup_scope_review import ARMS, LABELS, PRICES, anonymous_counts


def _need(condition):
    if not condition:
        raise ValueError("Inconsistent v67 overlap")


def possible_histograms(n, marginal, shared):
    """Binary three-set frequency histograms compatible with all pairwise counts.

    shared is AB, AC, BC. A zero means 'not an observed hit', never 'success'.
    """
    a, b, c = marginal
    ab, ac, bc = shared
    _need(all(type(k) is int and 0 <= k <= n for k in (a, b, c, ab, ac, bc)))
    options = []
    for all_three in range(min(ab, ac, bc)+1):
        single = (a-ab-ac+all_three, b-ab-bc+all_three, c-ac-bc+all_three)
        double = (ab-all_three, ac-all_three, bc-all_three)
        neither = n-sum(single)-sum(double)-all_three
        if min(*single, *double, neither) >= 0:
            options.append([neither, sum(single), sum(double), all_three])
    _need(options)
    return options


def _histogram(values):
    counts = Counter(values)
    _need(set(counts) <= set(range(4)))
    return [counts[i] for i in range(4)]


def count(rows, science):
    """Use verified records only, preserving the six-decision matched denominator."""
    anonymous_counts(rows, science)
    panels = {i: {} for i in range(1, 33)}
    for row in rows:
        action = row["result"]
        _need(action is not None)
        panels[row["owner"]][row["arm"], *row["cell"]] = (
            action["cost"] if action["delivered"] else None
        )

    def tally(panel):
        _need(set(panel) == set(product(ARMS, PRICES, LABELS)))
        observed = equal = single = 0
        for tag in LABELS:
            hit = panel["procedure", "changed", tag] == 34
            ok = all(panel[a, "stable", tag] == 22 and panel[a, "changed", tag] in (22, 34)
                     for a in ARMS)
            observed += hit
            equal += ok
            single += ok and hit and all(panel[a, "changed", tag] == 22
                                         for a in ("facts", "awm_rule"))
        return observed, equal, single

    values = list(map(tally, panels.values()))
    return {name: _histogram(col) for name, col in
            zip(("expensive", "matched", "only_procedure"), zip(*values), strict=True)}


def check(histograms, science):
    """Check aggregate constraints. Actual history membership needs the private join."""
    _need(set(histograms) == {"expensive", "matched", "only_procedure"})
    for h in histograms.values():
        _need(type(h) is list and len(h) == 4 and sum(h) == 32
              and all(type(v) is int and 0 <= v <= 32 for v in h))
    _need(science["observed"] == science["assigned"] == 576)
    table = science["by_price"]
    changed = table["changed"]["arms"]
    arm = changed["procedure"]
    marginal = [arm["labels"][t]["counts"]["old"] for t in LABELS]
    shared = [arm["pairs"][k]["transitions"]["old"]["old"] for k in
              ("neutral_minus_record", "method_minus_neutral", "method_minus_record")]
    options = possible_histograms(32, marginal, shared)
    _need(histograms["expensive"] in options)
    for i in range(1, 4):
        _need(sum(histograms["only_procedure"][i:]) <=
              min(sum(histograms[key][i:]) for key in ("expensive", "matched")))

    def total(name):
        return sum(i*n for i, n in enumerate(histograms[name]))

    coverage = []
    strict = []
    for t in LABELS:
        stable = [table["stable"]["arms"][a]["labels"][t]["counts"]["old"] for a in ARMS]
        now = [changed[a]["labels"][t]["counts"] for a in ARMS]
        good = stable + [c["old"]+c["other"] for c in now]
        target = stable + [now[0]["other"], now[1]["old"], now[2]["other"]]
        for collection, sizes in ((coverage, good), (strict, target)):
            collection.append((max(0, sum(sizes)-5*32), min(sizes)))
    for name, bounds in (("matched", coverage), ("only_procedure", strict)):
        _need(sum(lo for lo, _ in bounds) <= total(name) <= sum(hi for _, hi in bounds))
    _need(total("only_procedure") >= total("expensive") - (96-total("matched"))
          - sum(changed[a]["labels"][t]["counts"]["old"]
                for t in LABELS for a in ("facts", "awm_rule")))
    return options
