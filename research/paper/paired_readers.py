"""Descriptive reader comparisons on natural tasks in the four dual-reader releases.

Each comparison uses four observations of one layout. There is no rerandomization
of reader identities, and no pooling across protocols.
"""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations, product

from research.paper.acquisition_roles import encode, read, release, require, rows

TARGET = "gpt-6-luna"
READERS = ("origin", "transfer")
ARMS = ("facts", "procedure")
CELLS = set(product(READERS, ARMS))
LAYOUT = ("cohort", "world", "layout", "menu", "openness", "panel", "level")
NO_MEMORY = sha256(b"null").hexdigest()


def flag(row, name):
    require(row[name] in {"True", "False"}, "Missing binary measure")
    return int(row[name] == "True")


def key(row):
    return tuple(row.get(k, "") for k in LAYOUT)


def check_roles(histories, episodes, calls):
    """Check model labels against the complete multiset, including repeated inputs."""
    require(len(set(c["slot"] for c in calls)) == len(calls), "Repeated decision")
    require(all(c["status"] == "completed" for c in calls), "Incomplete decision")
    writers = {n: h["source_model"] for n, h in histories.items()}
    writes = Counter(c["cohort"] for c in calls if c["phase"] == "memory")
    require(writes == Counter(histories.keys()), "Missing or repeated write attempt")
    for c in calls:
        if c["phase"] != "evaluation":
            require(c["phase"] in {"memory", "learning"} and writers[c["cohort"]] == c["model"],
                    "Learning identity")
    supplied = Counter((c["model"], c["cohort"], c["request_sha256"], c["payload_sha256"], c["content_sha256"])
                       for c in calls if c["phase"] == "evaluation")
    observed = Counter((e["reader_model"], e["cohort"], s["request_sha256"], s["payload_sha256"], s["content_sha256"])
                       for e in episodes for s in e["states"])
    require(observed == supplied, "Decision and reader disagree")


def quartets(n):
    root = release(n)
    report = read(root / "result.json")
    logs = read(root / "model-decisions.json")
    check = read(root / "verification.json")
    evidence = (Counter(c["model"] for c in logs) == check["actual_model_high_request_verified"]
                if n == 5 else check["verified_native_model_and_high_requests"] == len(logs))
    require(check["status"] == "passed" and evidence, "Original check missing")
    histories = {h["cohort"]: h for h in report["histories"]}
    require(len(histories) == len(report["histories"]) == report["cohorts"], "Duplicate acquisition")
    check_roles(histories, report["episodes"], logs)
    groups = defaultdict(dict)
    initial = {}
    all_rows = rows(root / "analysis" / "episodes.csv")
    require(len(all_rows) == len({r["first_slot"] for r in all_rows}), "Repeated initial position")
    for e, r in zip(report["episodes"], all_rows, strict=True):
        for field in ("arm", "source_model", "reader_model", "reader_kind", "first_slot",
                      *LAYOUT, "probe"):
            if field in r:
                require(str(e[field]) == r[field], "Wrong task or reader")
        require(flag(r, "exact") == e["result"]["exact"]
                and int(r["charged_work"]) == e["result"]["charged_work"], "Result mismatch")
        h = histories[e["cohort"]]
        require(e["source_model"] == h["source_model"] != TARGET
                and e["historical_facts_sha256"] == h["facts_sha256"], "History mismatch")
        reader, arm = r["reader_kind"], r["arm"]
        require((reader, arm) in CELLS, "Unknown condition")
        require(r["reader_model"] == (TARGET if reader == "transfer" else h["source_model"]),
                "Unexpected reader")
        exposed = arm == "procedure" and h["write"]["accepted"]
        require(e["memory_exposed"] == exposed == flag(r, "exposed" if n == 8 else "memory_exposed")
                and e["memory_sha256"] == (h["memory_sha256"] if exposed else NO_MEMORY),
                "Assignment is not necessarily exposure")
        if n == 8 and r["probe"] != "natural":
            continue
        require(e["initial_content_sha256"] == e["states"][0]["content_sha256"]
                and e["initial_request_sha256"] == e["states"][0]["request_sha256"], "First state")
        stamp = e["initial_content_sha256"], e.get("catalog_sha256"), e.get("anchor")
        require(initial.setdefault((key(r), arm), stamp) == stamp, "Mismatched material across readers")
        g = groups[key(r)]
        require((reader, arm) not in g, "Repeated reader/arm within job")
        g[reader, arm] = r
    complete, single = [], []
    for g in groups.values():
        if n == 7 and next(iter(g.values()))["menu"] != "source":
            require(set(g) == {("origin", a) for a in ARMS}, "Unplanned reader")
            single.append(g)
        else:
            require(g.keys() == CELLS, "Missing reader or condition")
            complete.append(g)
    expected = {5: (64, 0, 0), 6: (64, 0, 0), 7: (8, 48, 0), 8: (112, 0, 128)}
    require((len(complete), len(single), len(all_rows) - len(complete)*4 - len(single)*2)
            == expected[n], "Scope drift")
    return complete


def compare(groups, measure):
    """Count paired differences and their actual intersection on the same layout."""
    stats = {}
    effects = []
    for reader in READERS:
        off = [measure(g[reader, "facts"]) for g in groups]
        on = [measure(g[reader, "procedure"]) for g in groups]
        effect = [b - a for a, b in zip(off, on, strict=True)]
        effects.append(effect)
        for k, v in (("facts", sum(off)), ("procedure", sum(on)),
                     ("plus", effect.count(1)), ("minus", effect.count(-1))):
            stats[reader + "_" + k] = v
    pairs = Counter(zip(*effects, strict=True))
    stats.update(both_plus=pairs[1, 1], both_minus=pairs[-1, -1],
                 opposite=pairs[1, -1]+pairs[-1, 1], both_unchanged=pairs[0, 0])
    return stats


def summary(n, tasks, metric, measure, width="all"):
    first = [g["origin", "procedure"] for g in tasks]
    require(len({(r["world"], r["source_model"], r.get("panel")) for r in first}) == 1,
            "Mixed tariff, author or world")
    lead = first[0]
    row = dict(version=n, author=lead["source_model"], transfer=TARGET,
               world=lead["world"], panel=lead.get("panel", "all"), width=width,
               measure=metric, histories=len({r["cohort"] for r in first}), layouts=len(first),
               exposed=sum(flag(r, "exposed" if n == 8 else "memory_exposed") for r in first))
    row.update(compare(tasks, measure))
    joint = [g for g in tasks if all(flag(r, "exact") for r in g.values())]
    row["all_delivered"] = len(joint)
    for reader in READERS:
        row[reader + "_joint_work_delta"] = (sum(int(g[reader, "procedure"]["charged_work"])
                                                 - int(g[reader, "facts"]["charged_work"])
                                                 for g in joint) if joint else "")
    return row


def products():
    results = []
    for n in (5, 6, 7, 8):
        groups = defaultdict(list)
        for g in quartets(n):
            r = g["origin", "facts"]
            groups[r["source_model"], r["world"], r.get("panel", "all")].append(g)
        for (_, world, panel), tasks in sorted(groups.items()):
            metrics = [("delivery", lambda x: flag(x, "exact"))]
            if world == "changed":
                if n == 5:
                    metrics.append(("old_order", lambda x: int(int(x["informed_old_order_attempts"]) > 0)))
                else:
                    field = "any_informed_wrong" if n == 8 else "wrong"
                    metrics.append(("old_order", lambda x: flag(x, field)))
            if n == 8:
                metrics.append(("charged_anchor" if panel == "swap" else "original_anchor",
                                lambda x: flag(x, "costly_anchor" if x["panel"] == "swap" else "informed_anchor")))
            by_width = defaultdict(list)
            for g in tasks:
                by_width[g["origin", "facts"]["level" if n == 8 else "openness"]].append(g)
            for name, fn in metrics:
                results.append(summary(n, tasks, name, fn))
                if len(by_width) > 1:
                    for width, subset in sorted(by_width.items()):
                        results.append(summary(n, subset, name, fn, width))
    return encode(results)


def price_switch():
    """Natural price reversals. The last three rows condition on observed actions."""
    tasks = [g for g in quartets(8) if g["origin", "facts"]["panel"] == "swap"]
    require(len(tasks) == 48, "Natural reversals")
    for g in tasks:
        for r in g.values():
            if flag(r, "costly_anchor"):
                require(flag(r, "informed_read") and r["informed_loss"] == "3072",
                        "Costly first read must have a measured opportunity cost")
    result = []
    for scope, criteria in (("all", ()), ("informed", ("informed_read",)), ("delivered", ("exact",)),
                            ("both", ("informed_read", "exact"))):
        subset = [g for g in tasks if all(flag(r, f) for r in g.values() for f in criteria)]
        row = dict(scope=scope, layouts=len(subset))
        row.update(compare(subset, lambda r: flag(r, "costly_anchor")))
        shared = [g for g in subset if all(flag(g[k, "procedure"], "costly_anchor")
                                          and not flag(g[k, "facts"], "costly_anchor") for k in READERS)]
        row["shared_histories"] = len({g["origin", "procedure"]["cohort"] for g in shared})
        for reader in READERS:
            row[reader + "_work_delta"] = (
                sum(int(g[reader, "procedure"]["charged_work"]) - int(g[reader, "facts"]["charged_work"])
                    for g in subset) if "exact" in criteria and subset else "")
        result.append(row)
    return encode(result)


def possible_masks(grid, reader, columns):
    """All binary tables with these history totals and width totals."""
    totals = Counter(w for row in grid.values() for w, hits in row.items() if hits[reader])
    options = [combinations(columns, sum(v[reader] for v in row.values())) for row in grid.values()]
    for fill in product(*options):
        if Counter(w for widths in fill for w in widths) == totals:
            yield frozenset((i, w) for i, widths in enumerate(fill) for w in widths)


def overlap_support(grid):
    """Vary the arrangement of positive switches, preserving both margins separately."""
    columns = sorted(next(iter(grid.values())))
    require(columns and all(sorted(r) == columns for r in grid.values()), "Incomplete width panel")
    require(all(len(v) == 2 and set(v) <= {0, 1} for r in grid.values() for v in r.values()),
            "Need two binary indicators per cell")
    left, right = [list(possible_masks(grid, k, columns)) for k in range(2)]
    actual = sum(all(v) for row in grid.values() for v in row.values())
    support = {len(a & b) for a in left for b in right}
    require(actual in support, "Observed overlap is not attainable")
    return dict(layouts=len(grid)*len(columns), origin_tables=len(left), transfer_tables=len(right),
                minimum=min(support), observed=actual, maximum=max(support))


def price_support():
    panels = defaultdict(lambda: defaultdict(dict))
    for group in quartets(8):
        r = group["origin", "facts"]
        if r["panel"] == "swap":
            row = panels[r["world"]][r["cohort"]]
            require(r["level"] not in row, "Repeated width")
            row[r["level"]] = tuple(int(flag(group[k, "procedure"], "costly_anchor")
                                        > flag(group[k, "facts"], "costly_anchor")) for k in READERS)
    require(set(panels) == {"stable", "changed"} and all(len(g) == 8 for g in panels.values()),
            "Need both worlds and all histories")
    return encode([dict(world=w, **overlap_support(grid)) for w, grid in sorted(panels.items())])
