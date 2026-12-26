"""Rebuild the manuscript's outcome tables from deidentified intermediate records, without model access."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from fractions import Fraction
import hashlib
import io
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]/"benchmark-results"
READS = "release-v2-commitment-cost-20261209"
SOURCES = "release-v28-competing"
BOUND = "release-v41-bound-release"
ORDERS = "release-v42-third-contract"
FREE = "release-v43-nested-rollup"
PRICED = "release-v44-priced-rollup"
REPLICATION = "release-v45-price-replication"
MASKS = "identification-controls/order-fields"


def paper_text(path):
    """Use Git LF spelling across worktrees. Never change the study files."""
    return path.read_bytes().replace(b"\r\n", b"\n")


class Records:
    def __init__(self, root):
        self.root = root
        self.used = {}

    def read(self, study, name):
        key = study+"/"+name
        data = paper_text(self.root/key)
        self.used[key] = hashlib.sha256(data).hexdigest()
        if name.endswith(".csv"):
            return list(csv.DictReader(io.StringIO(data.decode("utf-8"))))
        return json.loads(data)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def group(rows, key, arm):
    paired = defaultdict(dict)
    seen = set()
    for row in rows:
        k, a = key(row), row[arm]
        require(a not in paired[k], "Repeated position")
        if "slot" in row:
            require(row["slot"] not in seen, "Slot used twice")
            seen.add(row["slot"])
        paired[k][a] = row
    return list(paired.values())


def swaps(scores, original=None):
    """Keep zero scores and the magnitudes of both one- and two-point swaps."""
    weights = {0: 1}
    for score in scores:
        update = Counter()
        for v, n in weights.items():
            update[v+score] += n
            update[v-score] += n
        weights = update
    value = sum(scores)
    tail = sum(n for k, n in weights.items() if abs(k) >= abs(value))
    probability = Fraction(tail, 2**len(scores))
    if original is not None:
        require(original["two_sided_p"] == float(probability) and original["net"] == value,
                "Registered test inconsistent with rows")
    return dict(scenes=len(scores), nonzero=sum(s != 0 for s in scores), net=value,
                exact_tail=str(probability), p=float(probability))


def difference(pairs, correct, treatment, reference):
    counts = Counter((correct(p[reference]), correct(p[treatment])) for p in pairs)
    return dict(n=len(pairs), both=counts[True, True], neither=counts[False, False],
                rescue=counts[False, True], loss=counts[True, False],
                reference=counts[True, True]+counts[True, False],
                treatment=counts[True, True]+counts[False, True])


def reads(db):
    records = db.read(READS, "result.json")["episodes"]
    principal = [r for r in records if r["phase"] == "principal"]
    pairs = group(principal, lambda r: (r["cohort"], r["world"], r["price"], r["openness"]), "arm")

    def exact(e):
        return e["result"]["exact"]

    effects = [r for r in db.read(READS, "paired-outcomes.csv")
               if r["comparison"] == "workflow_minus_facts" and r["phase"] == "principal"]
    published = {(int(r["cohort"]), r["world"], r["price"], int(r["openness"])): r for r in effects}
    require(len(effects) == len(published) == len(pairs), "Incorrect number of paired read records")
    for p in pairs:
        note, off = p["solidified"], p["facts"]
        r = published.pop(tuple(off[k] for k in ("cohort", "world", "price", "openness")))
        full = exact(off) and exact(note)
        gap = note["result"]["total_read_bytes"]-off["result"]["total_read_bytes"]
        require(r["jointly_exact"] == str(full) and r["total_bytes_effect"] == (str(gap) if full else "")
                and int(r["exact_effect"]) == exact(note)-exact(off), "Paired read record differs")
    early = {a: sum(p[a]["result"]["first_paid_old_pack_before_catalog"] for p in pairs)
             for a in ("solidified", "facts")}
    changed, branch = {}, {}
    for price in ("original", "low_upfront"):
        windows = {}
        for k in (1, 2, 4, 8):
            ds = [p["solidified"]["result"]["total_read_bytes"]-p["facts"]["result"]["total_read_bytes"]
                  for p in pairs if p["facts"]["world"] == "changed" and p["facts"]["price"] == price
                  and p["facts"]["openness"] == k and all(exact(a) for a in p.values())]
            windows[str(k)] = dict(joint=len(ds), mean=sum(ds)/len(ds) if ds else None)
        changed[price] = windows
        staged = [e["result"]["at_inspection"] for e in records if e["phase"] == "conditional"
                  and e["price"] == price]
        gaps = [s["finish_workspace_bytes"]-s["cheapest_restart_bytes"] for s in staged]
        branch[price] = dict(n=len(staged), resets=sum(s["did_reset_after_catalog"] for s in staged),
                             remaining_gap_min=min(gaps), remaining_gap_max=max(gaps))
    return dict(failed_read_bytes=[r["result"]["total_read_bytes"] for r in principal if not exact(r)],
                early_reads=early, principal=difference(pairs, exact, "solidified", "facts"),
                joint_changed_bytes=changed, conditional=branch)


def competing(db, bound):
    study = BOUND if bound else SOURCES
    rows = db.read(study, "analysis/decisions.csv")
    data = db.read(study, "analysis/scores.json")["registered"]
    if bound:
        mapping = {r["slot"]: r for h in db.read(study, "plan.json")["schedule"] for r in h["sequence"]}
        pairs = group(rows, lambda r: r["scene"], "arm")
        a, b, reference = "A", "B", "off"

        def correct(row):
            return row["product"] == row["target"]

        def chooses(pair, arm, source):
            return pair[arm]["product"] == str(mapping[pair[source]["slot"]]["source_order"])
    else:
        pairs = group(rows, lambda r: (r["block"], r["target"], r["width"]), "view")
        a, b, reference = "east", "west", "none"

        def correct(row):
            return row["product"] == "accepted"

        def chooses(pair, arm, source):
            return pair[arm]["product"] == source
    both = Counter()
    assigned, rival, scores = 0, 0, []
    for p in pairs:
        own = int(chooses(p, a, a))+int(chooses(p, b, b))
        other = int(chooses(p, a, b))+int(chooses(p, b, a))
        assigned += own
        rival += other
        if own == 2:
            both[p[a]["target"]] += 1
        scores.append((own-other)*int(correct(p[reference]) or not bound))
    return dict(exposures=2*len(pairs), own=assigned, rival=rival, dual_matches=dict(both),
                comparison={arm: difference(pairs, correct, arm, reference) for arm in (a, b, "matched")},
                test=swaps(scores, data))


def third(db):
    rows = db.read(ORDERS, "analysis/decisions.csv")
    all_cells = group(rows, lambda r: (r["group"], r["scene"]), "arm")
    pairs = [x for x in all_cells if "uniform" in x]

    def correct(r):
        return r["goal"] == r["product"]

    signs = [int(correct(x["off"]))*(correct(x["mixed"])-correct(x["uniform"])) for x in pairs]
    losses = [p["uniform"] for p in pairs if correct(p["off"]) and not correct(p["uniform"])]
    return dict(groups=len({r["group"] for r in rows}), own_on_loss=sum(r["product"] == r["old"] for r in losses),
                comparison={a: difference(pairs, correct, a, "off") for a in ("uniform", "mixed")},
                test=swaps(signs, db.read(ORDERS, "analysis/scores.json")["registered"]))


def trace(db):
    rows = db.read(MASKS, "evidence.json")["studies"].values()
    require(all(r["support"]["full"] == [r["net"]] for r in rows), "Full signature mismatch")
    return dict(studies=len(rows), decisions=sum(r["decisions"] for r in rows),
                ambiguous=sum(len(set(r["support"]["none"])) > 1 for r in rows),
                opposite=sum(any(v*r["net"] < 0 for v in r["support"]["none"]) for r in rows))


def plans(db, priced):
    study = PRICED if priced else FREE
    rows = db.read(study, "analysis/pairs.csv")
    reference = db.read(study, "analysis/summary.json")["registered"]
    require(len({p["scene"] for p in rows}) == len(rows), "Repeated ledger scene")
    require(len({p[a+"_slot"] for p in rows for a in ("note", "off")}) == 2*len(rows), "Crossed pair")
    def describe(items):
        paired = [{"note": p["note_delivered"], "off": p["off_delivered"]} for p in items]
        return dict(**difference(paired, lambda x: x == "True", "note", "off"),
                    different_plans=sum(p["note_plan"] != p["off_plan"] for p in items),
                    old={a: sum(p[a+"_plan"] == p["previous"] for p in items) for a in ("note", "off")})
    stable = [p for p in rows if p["changed"] == "False"]
    changed = [p for p in rows if p["changed"] == "True"]
    eligible = [p for p in changed if not priced or (p["ledger"] == "growing" and int(p["width"]) >= 2)]
    signs = [(p["note_plan"] == p["previous"])-(p["off_plan"] == p["previous"]) for p in eligible]
    result = dict(stable=describe(stable), changed=describe(changed), primary=describe(eligible),
                  test=swaps(signs, reference) if signs else None)
    if priced:
        common = [p for p in eligible if p["note_delivered"] == p["off_delivered"] == "True"]
        gaps = [int(p["note_price"])-int(p["off_price"]) for p in common]
        result.update(joint_price=dict(n=len(gaps), total=sum(gaps), mean=sum(gaps)/len(gaps) if gaps else None))
    else:
        result["widest"] = {}
        for condition, selected in (("stable", stable), ("changed", changed)):
            wide = [r for r in selected if r["width"] == "4" and r["ledger"] == "growing"]
            alt = {a: sum(p[a+"_delivered"] == "True" and p[a+"_plan"] != p["closest"] for p in wide)
                   for a in ("note", "off")}
            result["widest"][condition] = dict(**describe(wide), alternatives=alt)
        entries = db.read(study, "analysis/substitutions.csv")
        final, = [r for r in entries if r["ledger"] == "growing_minus_flat"
                  and r["changed"] == "True" and r["width"] == "4" and r["arm"] == "note_minus_off"]
        require(2*int(final["net"]) == int(final["credit_twice"])+int(final["choice_twice"]),
                "Reconstruction does not add up")
        result["substitution"] = dict(net=int(final["net"]), credit=int(final["credit_twice"])/2,
                                      choice=int(final["choice_twice"])/2)
    return result


def tariff_counts(rows, writers=6):
    """Only scientific margins. No account, model-call or participant records are needed."""
    expected = {(s, k) for s in ("stable", "reversed") for k in ("single", "multiple")}
    views = {}
    for row in rows:
        key = row["schedule"], row["options"]
        require(key in expected and key not in views, "Invalid condition")
        x = {k: int(v) for k, v in row.items() if k not in ("schedule", "options")}
        n = x["pairs"]
        require(n == writers*(5 if key[1] == "single" else 3), "Unexpected paired denominator")
        gap = x["joint_excess_difference"]
        require(all(0 <= value <= n for k, value in x.items() if k != "joint_excess_difference"),
                "Out-of-range count")
        joint = x["both_deliver"]
        deliveries = [joint+x[a+"_only_delivers"] for a in ("note", "off")]
        old = [x["both_old"]+x[a+"_only_old"] for a in ("note", "off")]
        best = [x[a+"_best"] for a in ("note", "off")]
        require(sum(deliveries)-joint <= n and x["both_old"] <= joint, "Invalid delivery margins")
        require(sum(old)-x["both_old"]+x["neither_old"] == n, "Old-choice margins")
        require(all(max(o, b) <= d for o, b, d in zip(old, best, deliveries)), "Unpaid solution")
        if key[1] == "single":
            require(old == best == deliveries and gap == 0 and x["both_old"] == joint,
                    "A mandatory plan cannot have avoidable cost")
        elif key[0] == "stable":
            require(old == best, "The old solution is cheapest at stable prices")
        else:
            require(all(o+b <= d for o, b, d in zip(old, best, deliveries)),
                    "The old solution cannot be cheapest here")
            if joint == n and sum(old)+sum(best) == 2*n:
                require(gap == 12*(old[0]-old[1]), "Old plan premium lost")
        require(abs(gap) <= 12*joint, "Out-of-range joint tariff")
        views[key] = x
    require(set(views) == expected, "Missing price comparison")
    main = views["reversed", "multiple"]
    pos, neg = main["note_only_old"], main["off_only_old"]
    scores = [1]*pos+[-1]*neg+[0]*(main["pairs"]-pos-neg)
    joint = main["both_deliver"]
    gap = main["joint_excess_difference"]
    return dict(level="aggregate outcomes only", test=swaps(scores) if scores else None,
                joint_price=dict(n=joint, total=gap, mean=gap/joint if joint else None),
                boxes={s+"_"+k: v for (s, k), v in views.items()})


def replication_counts(outcomes, profile, joint, widths):
    """Reconcile four files of aggregate data before checking the preregistered rule."""
    require(len(profile) == 16, "Missing ledger cells")
    authors = int(profile[0]["pairs"])
    require(0 <= authors <= 6, "Invalid enrollment")
    estimate = tariff_counts(outcomes, authors)
    arms = ("note", "off")
    grid, totals = {}, defaultdict(Counter)
    for row in profile:
        condition, ledger = row["schedule"], row["ledger"]
        x = {k: int(v) for k, v in row.items() if k not in ("schedule", "ledger")}
        w = x["width"]
        key = condition, ledger, w
        require(condition in ("stable", "reversed") and ledger in ("flat", "growing")
                and 1 <= w <= 4 and key not in grid, "Unexpected price cell")
        multiple = ledger == "growing" and w > 1
        require(x["feasible_plans"] == (w if multiple else 1) and x["pairs"] == authors,
                "Wrong task or missing writer")
        overlap, gap = x["both_deliver"], x["joint_excess_difference"]
        deliveries = [x[a+"_delivered"] for a in arms]
        require(0 <= overlap <= min(deliveries) and sum(deliveries)-overlap <= authors,
                "Unrealizable delivery margins")
        require(abs(gap) <= 12*overlap and gap % 2 == 0 and (multiple or gap == 0),
                "Impossible group cost")
        for a, d in zip(arms, deliveries):
            best, old = x[a+"_best"], x[a+"_old"]
            require(0 <= best <= d and 0 <= old <= d, "Overcounted invoice")
            if not multiple:
                require(best == old == d, "Single solution changed")
            elif condition == "stable":
                require(best == old, "Stable optimum differs")
            else:
                require(old+best <= d and (w != 2 or old+best == d), "Overlapping choices")
        label = condition+("_multiple" if multiple else "_single")
        totals[label].update(x)
        grid[key] = x
    for key, box in estimate["boxes"].items():
        merged = totals[key]
        for k in ("pairs", "both_deliver", "joint_excess_difference"):
            require(merged[k] == box[k], "Aggregates do not match profile")
        for a in arms:
            require(merged[a+"_best"] == box[a+"_best"]
                    and merged[a+"_old"] == box["both_old"]+box[a+"_only_old"]
                    and merged[a+"_delivered"] == box["both_deliver"]+box[a+"_only_delivers"],
                    "Action totals differ")
    require(len(widths) == 3, "Missing width")
    for w, r in enumerate(widths, 2):
        x = grid["reversed", "growing", w]
        require({k: int(v) for k, v in r.items()} ==
                dict(feasible_plans=w, pairs=authors, note_costly_old=x["note_old"], off_costly_old=x["off_old"]),
                "Costly old count differs by width")

    categories = {"best", "old", "middle", "failure"}
    matrix = {}
    for row in joint:
        name = row["workflow"]
        require(name in categories and name not in matrix and set(row) == categories|{"workflow"},
                "Unexpected matched categories")
        matrix[name] = {k: int(row[k]) for k in sorted(categories)}
        require(min(matrix[name].values()) >= 0, "Negative cell")
    require(set(matrix) == categories, "Incomplete matched categories")
    main = estimate["boxes"]["reversed_multiple"]
    require(sum(sum(x.values()) for x in matrix.values()) == main["pairs"]
            and matrix["old"]["old"] == main["both_old"], "Bad paired denominator")
    for a in arms:
        counts = {c: (sum(matrix[c].values()) if a == "note" else
                      sum(row[c] for row in matrix.values())) for c in categories}
        require(counts["old"] == main[a+"_only_old"]+main["both_old"]
                and counts["best"] == main[a+"_best"]
                and main["pairs"]-counts["failure"] == main["both_deliver"]+main[a+"_only_delivers"],
                "Inconsistent primary margins")
    paid = categories-{"failure"}
    require(sum(matrix[i][j] for i in paid for j in paid) == main["both_deliver"], "Bad joint count")
    saves = paid-{"old"}
    harm = sum(matrix["old"][x] for x in saves)
    benefit = sum(matrix[x]["old"] for x in saves)
    protected, lost = matrix["old"]["failure"], matrix["failure"]["old"]
    rest = main["joint_excess_difference"]-12*(harm-benefit)
    note_middle = sum(matrix["middle"][j] for j in paid)
    off_middle = sum(matrix[i]["middle"] for i in paid)
    require(2*note_middle-10*off_middle <= rest <= 10*note_middle-2*off_middle, "Impossible remainder")
    test = estimate["test"]
    require((test["net"] if test else 0) == harm-benefit+protected-lost, "Old contrast mismatch")
    estimate.update(enrolled=authors, matched_classes=matrix, old_vs_cheaper=harm,
                    cheaper_vs_old=benefit, old_vs_failed=protected, failed_vs_old=lost, remainder=rest,
                    criterion=(test["net"] > 0 and test["p"] <= .05) if test else None)
    return estimate


def replication_table(analysis):
    rows = []
    for label, key in (("Pilot", "prices"), ("Replication", "replication")):
        study = analysis[key]
        x, test = study["boxes"]["reversed_multiple"], study["test"]
        plus, minus = x["note_only_old"], x["off_only_old"]
        line = [label, str(x["pairs"]), str(plus), str(minus), str(x["pairs"]-plus-minus),
                test["exact_tail"] if test else "NA", str(x["both_deliver"]),
                str(x["joint_excess_difference"]) if x["both_deliver"] else "NA"]
        rows.append("| "+" | ".join(line)+" |")
    return "\n".join(rows)


def tariff_table(analysis):
    matrix = []
    for schedule in ("stable", "reversed"):
        for kind in ("single", "multiple"):
            x = analysis["prices"]["boxes"][schedule+"_"+kind]
            joint = x["both_deliver"]
            fields = [schedule.capitalize(), kind, str(x["pairs"])]
            fields += [f'{joint+x[a+"_only_delivers"]} / {x[a+"_best"]}' for a in ("note", "off")]
            fields.extend((str(joint), str(x["joint_excess_difference"])))
            matrix.append("| "+" | ".join(fields)+" |")
    return "\n".join(matrix)


def read_table(analysis):
    block = analysis["read_cost"]["joint_changed_bytes"]
    matrix = []
    for price, label in (("original", "Original"), ("low_upfront", "Reduced")):
        values = [block[price][str(w)] for w in (1, 2, 4, 8)]
        require(all(x["joint"] == 4 for x in values), "Update joint read denominators")
        matrix.append("| "+label+" first-read price | "+" | ".join(f'{x["mean"]:g}' for x in values)+" |")
    return "\n".join(matrix)


def reconstruct(root=ROOT, include_priced=True, include_replication=False, include_interrupted=False):
    require(not (include_interrupted and include_replication), "Use exactly one status for the same draw")
    db = Records(root)
    results = dict(read_cost=reads(db), competing=competing(db, False), bound=competing(db, True),
                   third=third(db), masked_fields=trace(db), tolerance=plans(db, False))
    if include_priced:
        results["prices"] = tariff_counts(db.read(PRICED, "outcomes.csv"))
    if include_replication:
        require(include_priced, "Report pilot and replication separately")
        results["replication"] = replication_counts(*(db.read(REPLICATION, name+".csv") for name in
                                                      ("outcomes", "profile", "joint-choices", "opportunities")))
    if include_interrupted:
        from research.paper.stopped_prices import by_width, check_invoices, summarize

        require(include_priced, "Keep the original pilot visible")
        groups = db.read(REPLICATION, "stopped-groups.json")
        stopped = summarize(groups)
        check_invoices(groups, db.read(REPLICATION, "execution-counts.csv"))
        require(stopped["observed"] < 192, "Complete study given the wrong status")
        results["interrupted"] = dict(stopped, by_width=by_width(groups))
    return dict(results=results, inputs=db.used, model_calls=0)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--priced", action="store_true", help="Include the sealed price study in a new index")
    parser.add_argument("--replication", action="store_true", help="Include the sealed replication")
    parser.add_argument("--interrupted", action="store_true", help="Include the capped study as incomplete")
    args = parser.parse_args()
    reference_path = Path(__file__).with_name("evidence-index.json")
    reference = None if args.output else json.loads(reference_path.read_bytes())
    priced = args.priced if args.output else "prices" in reference["results"]
    replicate = args.replication if args.output else "replication" in reference["results"]
    stopped = args.interrupted if args.output else "interrupted" in reference["results"]
    record = reconstruct(include_priced=priced, include_replication=replicate, include_interrupted=stopped)
    article = Path(__file__).with_name("manuscript.md").read_text(encoding="utf-8")
    require(article.count(read_table(record["results"])) == 1, "Manuscript read table differs from raw episodes")
    if priced:
        require(article.count(tariff_table(record["results"])) == 1, "Manuscript price table differs from counts")
    if replicate:
        require(article.count(replication_table(record["results"])) == 1, "Replication table differs")
    if stopped:
        from research.paper.stopped_prices import manuscript_table

        require(article.count(manuscript_table(record["results"]["interrupted"])) == 1,
                "Interrupted comparison table differs")
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(record, stream, indent=2, sort_keys=True)
            stream.write("\n")
    else:
        require(record == reference, "The manuscript tables or their inputs have changed")
        print("Verified", len(record["results"]), "analyses from", len(record["inputs"]), "public inputs.")


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    main()
