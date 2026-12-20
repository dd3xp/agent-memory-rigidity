"""Reconstruct v22 from public finite actions, allocations and usage receipts."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from itertools import combinations
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .incumbent_control import equal_menu
from .incumbent_old_paths import finite_learning, replay
from .incumbent_public import check_ledger
from .incumbent_repairs import diagnose
from .reminder_design import ARMS, OWNERS, SOURCE, STUDY, allowed_slots
from .reminder_score import balance, summarize
from .runner import load, save
from .selective_graph import Graph, redact, sign_distribution
from .selective_public import table


def project(plan, report, audit):
    """Export finite commands only. Audit the exported form against the original execution."""
    allowed = allowed_slots(plan)
    enrolled = [{k: r[k] for k in ("owner", "deliveries", "note", "staged")}
                for r in report["enrollment"]["rows"]]
    decisions = [dict(slot=r["slot"], terminal=r["outcome"]["terminal"], commands=redact(r["commands"]))
                 for r in report["rows"]]
    data = dict(study=STUDY, enrolled=enrolled, lessons=finite_learning(plan, report["histories"]),
                decisions=decisions)
    ledger = []
    for c in audit:
        if any(c[k] != v for k, v in allowed[c["slot"]].items()):
            raise ValueError("Unregistered request metadata")
        attempts = [{k: a[k] for k in ("status", "receipt_sha256", "usage")} for a in c["physical_attempts"]]
        ledger.append(dict(slot=c["slot"], model=c["model"], reported_effort=c["reported_effort"],
                           status=c["status"], physical_attempts=attempts))
    result, stats, _ = restore(plan, data, ledger)
    reference = [dict(r, commands=redact(r["commands"])) for r in report["rows"]]
    if canonical(result) != canonical(reference) or stats != summarize(plan, report):
        raise ValueError("Projected action paths differ from the physical paths")
    return data, ledger


def _learning(plan, public):
    if (set(public) != {"study", "enrolled", "decisions", "lessons"} or public["study"] != STUDY
            or len(public["lessons"]) != 2*OWNERS):
        raise ValueError("Unexpected public data")
    lessons = []
    for person, row in zip(plan["acquisition"], public["enrolled"], strict=True):
        h = person["lesson"]["owner"]
        if (set(row) != {"owner", "note", "staged", "deliveries"} or row["owner"] != h
                or type(row["owner"]) is not int):
            raise ValueError("Unregistered history")
        episodes = [replay(person, i, public["lessons"][2*(h-1)+i]) for i in range(2)]
        if sum(r["outcome"] == "delivered" for r in episodes) != row["deliveries"]:
            raise ValueError("Mismatched delivery witness")
        lessons.extend(episodes)
    return lessons


def _triplets(rows):
    for i in range(0, len(rows), 3):
        items = rows[i:i+3]
        if (len({(r["group"], r["goal"]) for r in items}) != 1
                or {r["arm"] for r in items} != set(ARMS)):
            raise ValueError("Expected exactly three consecutive presentations of this state")
        yield {r["arm"]: r for r in items}


def _recount(rows, registered):
    # Independent of path categorization and of the registered binomial implementation.
    votes = Counter()
    for t in _triplets(rows):
        d, w = t["record"], t["note"]
        if d["goal"] == "neither":
            continue
        plus = w["commands"] == ["publish"] and d["outcome"]["delivered"]
        minus = d["commands"] == ["publish"] and w["outcome"]["delivered"]
        votes[int(plus)-int(minus)] += 1
    dist = sign_distribution(votes[1], votes[-1], sum(votes.values()))
    if (dist["n"] != registered["n"] or dist["two_sided_p"] != registered["two_sided_p"]
            or votes[1] != registered["note_failed_direct"] or votes[-1] != registered["record_failed_direct"]
            or votes[0] != registered["no_contribution"] or votes[1] - votes[-1] != registered["net"]):
        raise ValueError("Independent sign count differs")


def restore(plan, public, ledger):
    allowed = allowed_slots(plan)
    lessons = _learning(plan, public)
    enrolled = public["enrolled"]
    owners = {r["owner"] for r in enrolled if r["staged"]}
    records, stream = [], iter(public["decisions"])
    for group in plan["schedule"]:
        if group["owner"] not in owners:
            continue
        source = plan["acquisition"][group["owner"]-1]
        menu = equal_menu(source["menu_seed"], group)
        for item in group["sequence"]:
            d = next(stream, None)
            if not d or set(d) != {"slot", "commands", "terminal"} or d["slot"] != item["slot"]:
                raise ValueError("Missing or unplanned evaluation")
            graph = Graph(menu, source["lesson"]["orders"], item["goal"])
            outcome = graph.evaluate(d["terminal"], d["commands"])
            graph.distance.cache_clear()
            records.append(dict(**item, group=group["name"], commands=d["commands"], outcome=outcome))
    marker = object()
    if next(stream, marker) is not marker:
        raise ValueError("Additional decision")
    slots = check_ledger(allowed, records, ledger)
    for old in lessons:
        status = {"model_invalid_tool": "invalid_tool", "model_output_limit": "output_limit",
                  "model_blocked": "blocked"}.get(old["outcome"], "completed")
        if slots[old["slot"]]["status"] != status:
            raise ValueError("Old tool receipt mismatch")
    for p, entry in zip(plan["acquisition"], enrolled, strict=True):
        writer = p["slots"][f'old-{entry["owner"]}-write']
        if entry["note"] and slots[writer]["status"] != "completed":
            raise ValueError("Missing writer")
    enrollment = dict(rows=enrolled, counts=dict(eligible=len(owners)))
    stats = summarize(plan, dict(study=STUDY, enrollment=enrollment, rows=records))
    _recount(records, stats["registered"])
    return records, stats, lessons


def details(plan, rows):
    for i, item in enumerate(table(plan, rows)):
        item["position"] = 1 + i % 3
        item["order"] = "-".join(r["arm"] for r in rows[i-i%3:i-i%3+3])
        yield item


def _metrics(rows):
    successes = [r for r in rows if r["delivered"]]
    failure_work = sum(r["work"] for r in rows if not r["delivered"])
    minimum = sum(r["minimum"] for r in successes)
    extra = sum(r["excess"] for r in successes)
    cost = sum(r["work"] for r in rows)
    if minimum + extra + failure_work != cost:
        raise ValueError("Unbalanced work ledger")
    return dict(n=len(rows), delivered=len(successes), direct=sum(r["original_submitted"] for r in rows),
                efficient=sum(r["efficient"] for r in rows), actions=sum(r["actions"] for r in rows),
                first_delivered=sum(r["first_delivered"] for r in rows),
                first_site=dict(Counter(r["first_site"] for r in rows)),
                first_edit=dict(Counter(r["first_edit"] for r in rows)),
                first_method=dict(Counter(r["first_method"] for r in rows)),
                terminal=dict(Counter(r["terminal"] for r in rows)), work=cost,
                success_floor=minimum, success_excess=extra, failed_work=failure_work)


def _label(row):
    return ("direct" if row["original_submitted"] else "other") + ("_ok" if row["delivered"] else "_failed")


def tabulate(rows):
    """Keep all three-way outcome patterns, including zero votes."""
    triples = list(_triplets(rows))
    patterns = Counter(tuple(_label(t[a]) for a in ARMS) for t in triples)
    comparisons = {}
    for a, b in combinations(ARMS, 2):
        both = [t for t in triples if t[a]["delivered"] and t[b]["delivered"]]
        def only(left, right):
            return [t for t in triples if t[left]["delivered"] and not t[right]["delivered"]]
        left, right = only(a, b), only(b, a)
        events = sum(t[b]["original_submitted"] for t in left)
        reverse = sum(t[a]["original_submitted"] for t in right)
        comparisons[a+"_to_"+b] = dict(left_only=len(left), right_only=len(right), both=len(both),
                                        neither=len(triples)-len(left)-len(right)-len(both),
                                        right_direct_loss=events, left_direct_loss=reverse, net=events-reverse,
                                        both_work={arm: sum(t[arm]["work"] for t in both) for arm in (a, b)})
    return dict(states=len(triples), shared_prefix_work=13056*len(triples),
                arms={a: _metrics([t[a] for t in triples]) for a in ARMS}, comparisons=comparisons,
                patterns=[dict(zip(ARMS, p), n=n) for p, n in sorted(patterns.items())])


def stratify(items, stats):
    groups = defaultdict(list)
    for r in items:
        s = "stable" if r["goal"] == "neither" else "changed"
        for key in (s, f'{s}_h{r["history"]}', f'{s}_w{r["width"]}', f'{s}_{r["order"]}', "side_"+r["goal"]):
            groups[key].append(r)
    by_history = Counter()
    by_menu = defaultdict(Counter)
    for row in stats["changed"]:
        by_history[row["owner"]] += row["delta"]
        for arm in ARMS:
            by_menu[row["group"]][arm] += row[arm]["first_and_delivered"]
    return dict(strata={key: tabulate(rows) for key, rows in groups.items()},
                both_repairs={arm: sum(g[arm] == 2 for g in by_menu.values()) for arm in ARMS},
                menus=len(by_menu), owners={str(h): dict(net=n, omitting=stats["registered"]["net"]-n)
                                            for h, n in by_history.items()})


def costs(plan, ledger):
    slots = allowed_slots(plan)
    groups = defaultdict(list)
    for item in ledger:
        groups["all"].append(item)
        groups[slots[item["slot"]].get("arm", "acquisition")].append(item)
    return {name: dict(**usage_summary(group)[SOURCE],
                       echoed_high=sum(r["reported_effort"] == "high" for r in group),
                       retried_calls=sum(len(r["physical_attempts"]) > 1 for r in group),
                       recovered_attempts=sum(len(r["physical_attempts"])-1 for r in group))
            for name, group in groups.items()}


def repairs(plan, rows):
    groups = {g["name"]: g for g in plan["schedule"]}
    totals, diagnoses = defaultdict(Counter), {}
    for t in _triplets(rows):
        first = t["facts"]
        g = groups[first["group"]]
        source = plan["acquisition"][g["owner"]-1]
        graph = Graph(equal_menu(source["menu_seed"], g), source["lesson"]["orders"], first["goal"])
        condition = "stable" if first["goal"] == "neither" else "changed"
        for arm, row in t.items():
            outcome = diagnose(graph, row["outcome"]["terminal"], row["commands"])
            totals[condition+"_"+arm][outcome["category"]] += 1
            diagnoses[row["slot"]] = outcome
        graph.distance.cache_clear()
    return dict(counts=totals, decisions=diagnoses)


def derive(source, output):
    plan = load(source/"plan.json")
    ledger = load(source/"model-decisions.json")
    rows, stats, lessons = restore(plan, load(source/"actions.json"), ledger)
    items = list(details(plan, rows))
    save(output/"scores.json", stats)
    save(output/"learning.json", lessons)
    save(output/"strata.json", stratify(items, stats))
    save(output/"costs.json", costs(plan, ledger))
    save(output/"balance.json", balance(plan, ledger))
    save(output/"paths.json", {r["slot"]: r["outcome"] for r in rows})
    save(output/"repairs.json", repairs(plan, rows))
    if items:
        with (output/"decisions.csv").open("x", encoding="utf8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(items[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(items)
    return dict(paths=len(items), reproduced_sha256=digest(canonical(rows)), **stats["registered"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(derive(args.source, args.output))
