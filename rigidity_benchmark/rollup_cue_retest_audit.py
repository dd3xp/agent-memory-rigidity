"""Read anonymous tables only. Decompose changes to an already defined v65 endpoint.

The conditions for a strict loss include a matched control. Leaving that
category need not mean the workflow group stopped paying the higher price.
"""

from itertools import product

from research.build_reuse import canonical
from .rollup_cue_invoice import ARMS, PAIRS, PRICES, SIGNS, TERMS
from .rollup_cue_public import verify_summary
from .rollup_cue_retest import CHOICE, DIRECTION, REPEAT, STRICT
from .schedule_offers import require


N = 32
# Delivered outcomes at the new price, in (focus, reference) order.
ROUTES = {
    "harm": ("old", "alternative"), "benefit": ("alternative", "old"),
    "both_adjust": ("alternative", "alternative"), "both_repeat": ("old", "old"),
}


def _matrix(raw, height, width):
    require(isinstance(raw, list) and len(raw) == height)
    require(all(isinstance(row, list) and len(row) == width for row in raw))
    require(all(type(n) is int and 0 <= n <= N for row in raw for n in row))
    require(sum(map(sum, raw)) == N)
    return [list(row) for row in raw]


def _margins(table):
    return list(map(sum, table)), list(map(sum, zip(*table, strict=True)))


def _overlap(raw, labels, event):
    table = _matrix(raw["table"], len(labels), len(labels))
    i = labels.index(event)
    a, b = (side[i] for side in _margins(table))
    shared = table[i][i]
    return dict(table=table, event=event, earlier=a, later=b, repeated=shared,
                earlier_only=a-shared, later_only=b-shared,
                possible_overlap=[max(0, a+b-N), min(a, b)])


def _eligible(table):
    # REPEAT restricts "only" to comparable observations on both dates.
    valid = range(len(ROUTES))
    both = table[0][0]
    a = sum(table[0][i] for i in valid)-both
    b = sum(table[i][0] for i in valid)-both
    total = sum(table[i][j] for i in valid for j in valid)
    return [both, a, b, total-both-a-b, N-total]


def _check_choices(table, focus, reference):
    # Each of the fully identified strict transitions consumes one entry
    # in BOTH of the corresponding single-arm choice tables.
    for side, choices in enumerate((focus, reference)):
        remaining = {k: [r.copy() for r in v["table"]] for k, v in choices.items()}
        for (i, a), (j, b) in product(enumerate(STRICT), repeat=2):
            if "outside" not in (a, b):
                remaining["original"][0][0] -= table[i][j]
            if a in ROUTES and b in ROUTES:
                r, c = (CHOICE.index(ROUTES[t][side]) for t in (a, b))
                remaining["repriced"][r][c] -= table[i][j]
        require(all(n >= 0 for v in remaining.values() for row in v for n in row))


def _parse(data):
    choices = {arm: {p: _overlap(data["choices"][arm][p], CHOICE,
                                "old" if p == "repriced" else "alternative")
                     for p in PRICES} for arm in ARMS}
    contrasts = {}
    for a, b in PAIRS:
        key = a+"_vs_"+b
        raw = data["contrasts"][key]
        loss = _overlap(raw["strict"], STRICT, "harm")
        cross = _matrix(raw["repeat_by_conflict"], len(REPEAT), len(DIRECTION))
        require(_margins(cross)[0] == _eligible(loss["table"]))
        _check_choices(loss["table"], choices[a], choices[b])
        contrasts[key] = dict(strict=loss, repeat_by_conflict=cross)
    order = dict(choice=list(CHOICE), strict=list(STRICT), repeat=list(REPEAT), conflict=list(DIRECTION))
    expected = dict(histories=N, repeated_inputs=N*len(ARMS)*len(PRICES), states=order,
                    choices=choices, contrasts=contrasts)
    require(canonical(data) == canonical(expected))
    return expected


def _against_baseline(old, report):
    require(old["complete"] is True and old["support"]["observed"] == 1024
            and old["support"]["unknown"] == old["support"]["unopened"] == 0)
    for k, p in zip(("2-stable", "2-changed"), PRICES, strict=True):
        cell = old["scientific"]["assigned"]["cells"][k]
        for arm, pair in report["choices"].items():
            row = cell["totals"][arm]
            require(cell["n"] == N and row["absent"] == 0)
            delivered, kept = row["delivered"], row["old"]
            require(_margins(pair[p]["table"])[0] == [kept, delivered-kept, N-delivered])
    for arm in ("procedure", "awm_rule"):
        original = old["price_response"]["assigned"]["2"]["compared"][arm]
        strict = report["contrasts"][arm+"_vs_facts"]["strict"]
        require(original["other"] == 0 and _margins(strict["table"])[0] == [original[s] for s in STRICT])


def _against_new(summary, report):
    verify_summary(summary)
    for a, b in PAIRS:
        key = a+"_vs_"+b
        mirror = summary["descriptive_mirrors"]["comparisons"][key]
        pair = report["contrasts"][key]
        strict = dict(zip(STRICT, _margins(pair["strict"]["table"])[1], strict=True))
        # Unchanged names and rows sit on opposite PRICE sides of two different mirrors.
        for t, label in enumerate(("neither_costly", "both_costly")):
            higher, lower, equal, miss, _ = _margins(mirror[label]["original_by_repriced"])[t]
            if t:
                require(strict["harm"] <= higher and strict["benefit"] <= lower and strict["miss"] <= miss)
                require(strict["both_repeat"]+strict["both_adjust"] <= equal)
            else:
                require(N-strict["outside"] <= equal)
            outcomes = []
            for arm in (a, b):
                old, alternative, absent = _margins(report["choices"][arm][PRICES[t]]["table"])[1]
                outcomes.append((old, alternative, absent) if t else (alternative, old, absent))
            (x, y, u), (r, s, v) = outcomes
            # Recover the signed action difference for just this display from the eight terms.
            terms = summary["science"]["differences"][key]["terms"]
            vertex = sum(terms[k]["sum_numerators"]*sign[4*t] for k, sign in zip(TERMS, SIGNS, strict=True))
            require(vertex == 8*(2*t-1)*((x-y)-(r-s)))
            require(max(u, v) <= miss <= u+v)
            # Of equal deliveries, i are jointly expensive and equal-i jointly cheap.
            require(max(0, equal-y+lower, equal-s+higher) <= min(equal, x-higher, r-lower))

        first, second = [mirror[k]["all_four_delivered"] for k in ("letter_costly", "row_costly")]
        letter, row, tie, incomplete = _margins(pair["repeat_by_conflict"])[1]
        require(first+second-N <= N-incomplete <= min(first, second))
        if key in summary["vote_support"]:
            votes = summary["vote_support"][key]["name_minus_position"]
            # With all four conflict cells delivered, the full and delivered signs coincide.
            require(letter <= votes[0][0] and tie <= votes[1][1] and row <= votes[2][2])


def _transitions(pair):
    table = pair["strict"]["table"]
    old_loss = dict(zip(STRICT, table[0], strict=True))
    new_loss = dict(zip(STRICT, (r[0] for r in table), strict=True))
    directions = dict(zip(DIRECTION, pair["repeat_by_conflict"][0], strict=True))
    return dict(earlier_loss=sum(old_loss.values()), later_loss=sum(new_loss.values()),
                repeated=old_loss["harm"], comparable_both=N-_eligible(table)[-1],
                destinations=old_loss, origins=new_loss, conflicts_among_repeats=directions)


def audit_retest(data, baseline, summary):
    """Return counts, with no new statistical screen. Baseline is the v64 main35 section.

    Margins and feasibility bounds can reject inconsistencies. They cannot
    authenticate a history match, which requires the private checkpoints.
    """
    try:
        report = _parse(data)
        _against_baseline(baseline, report)
        _against_new(summary, report)
        return {key: _transitions(pair) for key, pair in report["contrasts"].items()}
    except (KeyError, ValueError, TypeError, IndexError) as exc:
        raise ValueError("Inconsistent repeat or release counts") from exc
