"""Second accounting path for a closed and settled v66 batch.

Use physical row identities, price strata and endpoint transitions to check
every component of the locked score. Keep the extra spending tables separate.
"""

from collections import Counter
from itertools import combinations

from .rollup_key_invoice import ARMS, GRID, check, match, rebuild


PRICES = ("original", "repriced")
PAIRS = (("procedure", "facts"), ("procedure", "awm_rule"), ("awm_rule", "facts"))
STATES = ("cheap", "costly", "rejected", "not_submitted")
AXES = ("price", "name", "key")
CUES = {(False, False): "neither", (True, False): "name_only",
        (False, True): "key_only", (True, True): "both"}


def _census(book):
    counts = dict(matches_untranslated_charges=sum(x.amount_paid for x in book if x.untranslated))
    for state in STATES:
        items = [x for x in book if x.state == state]
        counts[state] = len(items)
        counts[state+"_charges"] = sum(x.amount_paid for x in items)
        if state != "not_submitted":
            counts["matches_untranslated_"+state] = sum(x.untranslated for x in items)
    return counts


def _by_price(books, arm):
    output = {}
    for p, price in enumerate(PRICES):
        all_rows = [x for h in books for x in h[arm][p*4:p*4+4]]
        separate = [x for x in all_rows if x.distinct]
        common = [x for x in all_rows if not x.distinct]
        check((len(separate), len(common)) == (96, 32), "Unexpected need for conversion")
        output[price] = dict(all=_census(all_rows), different=_census(separate), coincident=_census(common))
    return output


def _pvalue(positive, negative):
    # Count binary sign assignments recursively, omitting ties.
    n = positive + negative
    if not n:
        return None
    ways = [1]
    for _ in range(n):
        ways = [x+y for x, y in zip([0]+ways, ways+[0], strict=True)]
    tail = sum(m for i, m in enumerate(ways) if abs(n-2*i) >= abs(positive-negative))
    return min(1, 6*tail/sum(ways))


def _test(pairs, weights):
    values, full = [], []
    low = high = 0
    for left, right in pairs:
        value = 0
        for x, y, w in zip(left, right, weights, strict=True):
            value += w*x.role - w*y.role
            for observation, scale in ((x, w), (y, -w)):
                low += observation.role*scale if observation.role else -abs(scale)
                high += observation.role*scale if observation.role else abs(scale)
        values.append(value)
        if all(x.role for x in left + right):
            full.append(value)
    votes = Counter((v > 0) - (v < 0) for v in values)
    prob = _pvalue(votes[1], votes[-1])
    total = sum(values)
    direction = (total > 0) - (total < 0)
    passed = bool(direction and votes[direction] > votes[-direction] and prob is not None and prob <= .05)
    return dict(positive=votes[1], negative=votes[-1], tied=votes[0], adjusted_p=prob,
                mean=total/256, sign_passed=passed, direction=direction if passed and direction*sum(full) > 0 else 0,
                complete_histories=len(full), complete_mean=sum(full)/(8*len(full)) if full else None,
                sensitivity=[low/256, high/256])


def _tests(pairs):
    # The columns are sorted in the order of the binary cube, independent of presentation order.
    n = (1, 1, -1, -1)*2
    k = (1, -1)*4
    return dict(name=_test(pairs, n), key=_test(pairs, k),
                name_minus_key=_test(pairs, [a-b for a, b in zip(n, k, strict=True)]))


def _adjacent(pairs, axis, price=None):
    links = [(i, j) for i, j in combinations(range(8), 2)
             if (i ^ j) == (4 >> axis) and (price is None or i//4 == price)]
    sides = ("focus", "reference")
    moves = {side+"_"+event: 0 for side in sides
             for event in ("changed_fields", "a_to_b", "b_to_a", "same_role")}
    joint = 0
    for i, j in links:
        for pair in pairs:
            if not all(book[t].role for book in pair for t in (i, j)):
                continue
            joint += 1
            for book, side in zip(pair, sides, strict=True):
                start, end = book[i], book[j]
                moves[side+"_changed_fields"] += start.fields != end.fields
                event = {2: "a_to_b", -2: "b_to_a", 0: "same_role"}[start.role - end.role]
                moves[side+"_"+event] += 1
    return dict(moves, joint=joint, incomplete=len(links)*len(pairs)-joint)


def _comparison(pairs, primary):
    bills = {}
    for i, (p, n, k) in enumerate(GRID):
        # Two-factor complements price by price. Measure spending in raw charge units.
        label = CUES[n != p, k != p]
        diffs = [a[i].amount_paid-b[i].amount_paid for a, b in pairs if a[i].role and b[i].role]
        counts = Counter(diffs)
        check(set(counts) <= {-12, 0, 12}, "Unexpected joint price difference")
        bills.setdefault(label, {})[PRICES[p]] = dict(
            joint=len(diffs), higher=counts[12], lower=counts[-12], same=counts[0], net=sum(diffs) if diffs else None)
    return dict(tests=_tests(pairs) if primary else {}, bills=bills,
                edges={k: _adjacent(pairs, j) for j, k in enumerate(AXES)},
                edges_by_price={price: {k: _adjacent(pairs, j, p) for j, k in enumerate(AXES) if j}
                                for p, price in enumerate(PRICES)})


def _decision(contrasts):
    records = [contrasts["procedure_vs_"+ref] for ref in ("facts", "awm_rule")]
    winners = []
    for item in records:
        directions = {k: v["direction"] for k, v in item["tests"].items()}
        cue = {1: "name", -1: "key"}.get(directions["name_minus_key"])
        winners.append(cue if cue and directions[cue] == 1 else None)
    if not winners[0] or winners[0] != winners[1]:
        return dict(leading=None, accompanied_by_excess_cost=None)
    cue = winners[0]
    supported = True
    for item in records:
        margins = {kind: sum(row["higher"] - row["lower"] for row in by_price.values())
                   for kind, by_price in item["bills"].items()}
        supported &= margins[cue+"_only"] > 0 and sum(margins.values()) > 0
    return dict(leading=cue, accompanied_by_excess_cost=supported)


def _account(entries):
    def paid(side):
        return sum(pair[side].amount_paid for pair in entries)

    return dict(count=len(entries), focus=paid(0), reference=paid(1))


def _spending(pairs, price):
    # Separate matched spending from one-sided and double failures. Equal
    # prices alone (even 22 or 34) never promote a rejected order to delivery.
    cells = [(a[i], b[i]) for a, b in pairs for i in range(price*4, price*4+4)]
    labels = {(False, False): "neither", (True, False): "focus_only",
              (False, True): "reference_only", (True, True): "both"}
    groups = {label: [] for label in labels.values()}
    for x, y in cells:
        groups[labels[bool(x.role), bool(y.role)]].append((x, y))
    out = {label: _account(group) for label, group in groups.items()}
    out["all"] = _account(cells)
    for name, side in (("focus", 0), ("reference", 1)):
        out[name+"_rejected_charges"] = sum(pair[side].amount_paid for pair in cells
                                           if pair[side].state == "rejected")
    return out


def _coincidences(pairs, prices):
    # Test actual fields against the unconverted cheap vector directly,
    # independently of the count-based compatibility calculation.
    joint = up = down = up_same = down_same = 0
    for a, b in pairs:
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            if i//4 not in prices or not x.role or not y.role:
                continue
            joint += 1
            if x.amount_paid > y.amount_paid:
                up += 1
                up_same += x.untranslated
            if x.amount_paid < y.amount_paid:
                down += 1
                down_same += y.untranslated
    net = 12*(up-down)
    return dict(joint=joint, omitted_pairs=128*len(prices)-joint,
                higher=up, lower=down, net=net if joint else None,
                higher_compatible=up_same, lower_compatible=down_same,
                higher_incompatible=up-up_same, lower_incompatible=down-down_same,
                residual_range=[net-12*up_same, net+12*down_same] if joint else None)


def reconcile(groups, seed, rows, science):
    """Use after authentication and settlement. Return fixed aggregate fields only."""
    books = rebuild(groups, seed, rows)
    conditions = {arm: _by_price(books, arm) for arm in ARMS}
    comparisons, spending, overlaps = {}, {}, {}
    for arm, ref in PAIRS:
        label = arm+"_vs_"+ref
        pairs = [(h[arm], h[ref]) for h in books]
        comparisons[label] = _comparison(pairs, arm == "procedure")
        spending[label] = {name: _spending(pairs, i) for i, name in enumerate(PRICES)}
        overlaps[label] = {name: _coincidences(pairs, (i,)) for i, name in enumerate(PRICES)}
        overlaps[label]["combined"] = _coincidences(pairs, (0, 1))
    match(science, dict(assigned=768, observed=768, histories=32, conditions=conditions,
                        comparisons=comparisons, conclusion=_decision(comparisons)),
          "Closed summary disagrees with the independent recount")
    return dict(spending=spending, overlaps=overlaps)
