"""Bound binary returns and summed paired charges after a fixed physical stop.

Input contains one aggregate row per price, ledger and width, plus a matrix of
choice categories on the registered comparison. It carries no assignment identities.
"""
from collections import Counter
from fractions import Fraction
from itertools import product

from .partial_pairs import bounds, discordances, tabulate, tail
from .rebuild import require


CATEGORIES = ("old", "best", "middle", "failure", "unobserved")
ARMS = ("note", "off")
GROUP = ("schedule", "ledger", "width")
BASE = ("planned", "complete", "joint", "gain", "loss", "both_failed", "gap")
METRICS = ("observed", "delivered", "best", "old", "alone", "alone_delivered", "alone_excess")
FIELDS = set(GROUP) | set(BASE) | {a+"_"+m for a in ARMS for m in METRICS}


def invoice_limits(n, gap, unknown, left, right):
    """Sharp marginal bounds, allowing any action per unobserved arm. No division by joint n."""
    n_left, regret_left = left
    n_right, regret_right = right
    require(0 <= regret_left <= 12*n_left and 0 <= regret_right <= 12*n_right
            and 0 <= unknown and unknown+n_left+n_right <= n, "Invalid singleton charges")
    center = gap+regret_left-regret_right
    return [center-12*(n_left+unknown), center+12*(n_right+unknown)]


def validate(row, authors):
    require(set(row) == FIELDS, "Unexpected profile columns")
    schedule, ledger, w = (row[k] for k in GROUP)
    require(schedule in ("stable", "reversed") and ledger in ("flat", "growing")
            and type(w) is int and w in range(1, 5), "Unrecognized price group")
    x = {k: row[k] for k in FIELDS-set(GROUP)}
    require(all(type(v) is int and (k == "gap" or v >= 0) for k, v in x.items()),
            "Expected integer aggregates")
    multiple = ledger == "growing" and w > 1
    selected = multiple and schedule == "reversed"
    n, full, joint, gain, loss, failed, gap = (x[k] for k in BASE)
    require(n == authors and joint+gain+loss+failed == full
            and full+x["note_alone"]+x["off_alone"] <= n, "Wrong matched denominator")
    require(abs(gap) <= 12*joint and gap % 2 == 0 and (multiple or gap == 0), "Impossible charge")
    for arm, extra in (("note", gain), ("off", loss)):
        total, ok, best, old, alone, single, cost = (x[arm+"_"+k] for k in METRICS)
        require(total == full+alone and ok == joint+extra+single and single <= alone
                and best <= ok and old <= ok, "Bad arm margins")
        require(cost <= 12*single and cost % 2 == 0 and (multiple or cost == 0), "Bad single charge")
        if not multiple:
            require(old == best == ok, "Sole feasible plan changed")
        elif not selected:
            require(best == old, "Stable minimum changed")
        else:
            require(old+best <= ok and (w > 2 or old+best == ok), "Old and cheapest must differ")
    return schedule+("_multiple" if multiple else "_single"), x


def attainable_decisions(grid):
    """Report whether compatible *complete* tables could meet the frozen rule."""
    possible = discordances(grid)
    verdicts = {a > b and tail(a, b) <= Fraction(1, 20) for a, b in possible}
    return dict(some_tables_pass=True in verdicts, all_tables_pass=False not in verdicts)


def primary(matrix, row):
    labels = set(CATEGORIES)
    require(set(matrix) == labels and all(set(v) == labels for v in matrix.values()),
            "Unexpected choice matrix")
    require(all(type(n) is int and n >= 0 for line in matrix.values() for n in line.values()),
            "Invalid choice cell")
    missing = "unobserved"
    ok = labels-{"failure", missing}
    count = Counter()
    old_pairs = []
    for a, b in product(CATEGORIES, repeat=2):
        n = matrix[a][b]
        count["planned"] += n
        old_pairs.extend([tuple(x if x in ("old", missing) else "other" for x in (a, b))]*n)
        for arm, own, rival in (("note", a, b), ("off", b, a)):
            if own == missing:
                continue
            for field, yes in (("observed", True), ("best", own == "best"), ("old", own == "old"),
                               ("delivered", own in ok), ("alone", rival == missing),
                               ("alone_delivered", rival == missing and own in ok)):
                count[arm+"_"+field] += n*yes
        if missing in (a, b):
            continue
        count["complete"] += n
        count[{(True, True): "joint", (True, False): "gain", (False, True): "loss",
               (False, False): "both_failed"}[a in ok, b in ok]] += n
    require(all(count[k] == row[k] for k in row if k != "gap" and not k.endswith("_excess")),
            "Choice matrix disagrees with the profile")
    for arm in ARMS:
        singles = {x: matrix[x][missing] if arm == "note" else matrix[missing][x] for x in ok}
        remainder = row[arm+"_alone_excess"]-12*singles["old"]
        require(2*singles["middle"] <= remainder <= 10*singles["middle"], "Wrong singleton fees")
    others = ok-{"old"}
    harm = sum(matrix["old"][b] for b in others)
    help_ = sum(matrix[a]["old"] for a in others)
    rest = row["gap"]-12*(harm-help_)
    left = sum(matrix["middle"][k] for k in ok)
    right = sum(matrix[k]["middle"] for k in ok)
    require(2*left-10*right <= rest <= 10*left-2*right, "Incompatible matched fees")
    grid = tabulate(old_pairs)
    limits = bounds(grid, row["planned"])
    charges = invoice_limits(row["planned"], row["gap"], matrix[missing][missing],
                             *((row[a+"_alone_delivered"], row[a+"_alone_excess"]) for a in ARMS))
    return dict(choice_grid=grid, old_limits=limits, hypothetical_rule=attainable_decisions(grid),
                old_vs_cheaper=harm, cheaper_vs_old=help_,
                other_cost_difference=rest, summed_joint_cost_limits=charges)


def summarize(data):
    require(set(data) == {"authors", "profile", "joint_choices"} and data["authors"] == 6,
            "Expected the frozen six-history design")
    seen, groups = set(), {}
    for row in data["profile"]:
        kind, metrics = validate(row, data["authors"])
        key = tuple(row[k] for k in GROUP)
        require(key not in seen, "Repeated profile row")
        seen.add(key)
        groups.setdefault(kind, Counter()).update(metrics)
    require(len(seen) == 16, "Missing price cell")
    groups = {k: dict(v) for k, v in groups.items()}
    return dict(groups=groups, observed=sum(x[a+"_observed"] for x in groups.values() for a in ARMS),
                complete=sum(x["complete"] for x in groups.values()),
                **primary(data["joint_choices"], groups["reversed_multiple"]))


def by_width(data):
    """Marginal completion limits on the primary contrast at each prespecified width."""
    limits = {}
    for r in data["profile"]:
        if (r["schedule"], r["ledger"]) != ("reversed", "growing") or r["width"] == 1:
            continue
        n = r["planned"]
        unknown = n-r["complete"]-r["note_alone"]-r["off_alone"]
        delta = r["note_old"]-r["off_old"]
        limits[str(r["width"])] = dict(
            planned=n, paired=r["complete"],
            net=[delta-(n-r["off_observed"]), delta+(n-r["note_observed"])],
            gap=invoice_limits(n, r["gap"], unknown,
                               *((r[a+"_alone_delivered"], r[a+"_alone_excess"]) for a in ARMS)),
        )
    require(set(limits) == {"2", "3", "4"}, "Expected the same three open widths")
    return limits


def check_invoices(data, invoices):
    """Reconcile the public operation ledger with observed choices and joint charges."""
    labels = set(GROUP) | {"arm"}
    numbers = {"n", "planned", "delivered", "absent", "rejected", "operations", "price",
               "rejected_price", "optimal", "old", "costly_old", "other_excess", "delivered_excess"}
    rows = {(x["schedule"], x["ledger"], str(x["width"])): x for x in data["profile"]}
    seen, paired = set(), Counter()
    for bill in invoices:
        require(set(bill) == numbers | labels, "Unexpected invoice fields")
        require(all(isinstance(bill[k], str) and bill[k].isascii() and bill[k].isdecimal()
                    for k in numbers), "Invalid charge or count")
        arm = bill["arm"]
        key = tuple(bill[k] for k in GROUP)
        require(arm in ARMS and key in rows and (key, arm) not in seen, "Wrong invoice group")
        seen.add((key, arm))
        row = rows[key]
        record = {k: int(bill[k]) for k in numbers}
        n, ok, rejected, absent, fee, extra, old, best = (
            record[k] for k in ("n", "delivered", "rejected", "absent", "rejected_price",
                                "delivered_excess", "old", "optimal"))
        require(record["planned"] == row["planned"] and n == ok+rejected+absent and
                (n, ok, old, best) == tuple(row[arm+"_"+k] for k in ("observed", "delivered", "old", "best")),
                "Invoice and arm counts disagree")
        require(record["operations"] == 7*(ok+rejected) and (fee > 0) == bool(rejected),
                "Rejected actions must incur the posted charges")
        changed = row["schedule"] == "reversed"
        multiple = row["ledger"] == "growing" and row["width"] > 1
        floor = 34 if changed and not multiple else 22
        costly = old if changed and multiple else 0
        middle = ok-best-costly
        require(record["price"] == floor*ok+fee+extra and record["costly_old"] == costly
                and record["other_excess"] == middle and extra % 2 == 0
                and 2*middle <= extra-12*costly <= 10*middle,
                "Posted charges or excess changed")
        single = row[arm+"_alone_excess"]
        require(single <= extra <= single+12*(ok-row[arm+"_alone_delivered"]), "Wrong singleton excess")
        paired[key] += (extra-single)*(1 if arm == "note" else -1)
    require(len(seen) == 32, "Missing invoice")
    for key, row in rows.items():
        require(-12*row["loss"] <= paired[key]-row["gap"] <= 12*row["gain"],
                "Joint costs and unmatched deliveries cannot explain invoice totals")


def manuscript_table(result):
    rows = []
    for name in ("stable_single", "stable_multiple", "reversed_single", "reversed_multiple"):
        x = result["groups"][name]
        scheme, count = name.split("_")
        amounts = [f'{x[a+"_delivered"]}/{x[a+"_observed"]}' for a in ARMS]
        fees = str(x["gap"]) if x["joint"] else "NA"
        fields = [scheme.capitalize(), count, f'{x["complete"]}/{x["planned"]}', *amounts,
                  str(x["joint"]), fees]
        rows.append("| "+" | ".join(fields)+" |")
    return "\n".join(rows)
