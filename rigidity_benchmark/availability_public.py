"""Public finite reproduction from roster, actions and transport totals alone."""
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
from .availability_design import ARMS, ATTEMPT_CAP, OWNERS, SOURCE, STUDY, allowed_slots
from .availability_score import label, summarize
from .availability_state import AvailabilityGraph, redact
from .runner import load, save
from .selective_graph import sign_distribution
from .selective_public import table


def project(plan, report, audit):
    """Permit only enumerated commands and numeric counts, never the writer text."""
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
        raise ValueError("Reconstructed paths or endpoint differ from physical replay")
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


def quartets(rows):
    for i in range(0, len(rows), 4):
        items = rows[i:i+4]
        if (len({(r["group"], r["goal"]) for r in items}) != 1
                or {r["arm"] for r in items} != set(ARMS)):
            raise ValueError("Expected four adjacent presentations of one state")
        yield {r["arm"]: r for r in items}


def _recount(rows, registered):
    """Compute the primary statistic again from final edge statuses and a sign convolution."""
    votes = Counter()
    for t in quartets(rows):
        keep, expired = t["note_keep"], t["note_expired"]
        if keep["goal"] == "neither":
            continue

        def vote(r):
            path = r["outcome"]["path"]
            return int(bool(path and path[-1]["status"] == "published"))

        votes[vote(expired) - vote(keep)] += 1
    dist = sign_distribution(votes[1], votes[-1], sum(votes.values()))
    if (dist["n"] != registered["n"] or dist["two_sided_p"] != registered["two_sided_p"]
            or votes[1] != registered["expired_only"] or votes[-1] != registered["available_only"]
            or votes[0] != registered["no_contribution"] or votes[1] - votes[-1] != registered["net"]
            or (votes[1] > votes[-1] and dist["two_sided_p"] <= .05) != registered["supports_improvement"]):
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
            graph = AvailabilityGraph(menu, source["lesson"]["orders"], item["goal"])
            keep = item["arm"].endswith("_keep")
            outcome = graph.evaluate(d["terminal"], d["commands"], keep)
            other = graph.evaluate(d["terminal"], d["commands"], not keep)
            eligible_direct = item["goal"] == "neither" and d["commands"] == ["publish"]
            if (outcome["work"] != other["work"]
                    or (outcome["delivered"] != other["delivered"]) != eligible_direct):
                raise ValueError("Mechanical availability effect outside stable direct publish")
            graph.distance.cache_clear()
            records.append(dict(**item, group=group["name"], commands=d["commands"], outcome=outcome))
    marker = object()
    if next(stream, marker) is not marker:
        raise ValueError("Additional decision")
    slots = check_ledger(allowed, records, ledger)
    if sum(len(v["physical_attempts"]) for v in slots.values()) > ATTEMPT_CAP:
        raise ValueError("Exceeded the physical send budget")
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


def product_label(goal, submitted):
    if submitted is None:
        return "no_product"
    if submitted == goal:
        return "accepted"
    if submitted == "neither":
        return "obsolete"
    if submitted == "both":
        return "changed_both"
    return "wrong_side" if goal != "neither" else "needless_change"


def details(plan, rows):
    for i, item in enumerate(table(plan, rows)):
        item["position"] = 1 + i % 4
        item["order"] = "-".join(r["arm"] for r in rows[i-i%4:i-i%4+4])
        outcome = rows[i]["outcome"]
        item["submitted"] = outcome["submitted"]
        item["product"] = product_label(item["goal"], outcome["submitted"])
        item["direct"] = item.pop("original_submitted")
        item["route"] = label(rows[i])["route"]
        switch = item["direct"] and item["goal"] == "neither"
        item["delivered_flipping_only_availability"] = item["delivered"] != switch
        item.pop("dominated_old")
        item["last_status"] = outcome["path"][-1]["status"] if outcome["path"] else item["terminal"]
        yield item


def _metrics(rows):
    winners = [r for r in rows if r["delivered"]]
    lost = sum(r["work"] for r in rows if not r["delivered"])
    minimum = sum(r["minimum"] for r in winners)
    extra = sum(r["excess"] for r in winners)
    total = sum(r["work"] for r in rows)
    if minimum + extra + lost != total:
        raise ValueError("Unbalanced work ledger")
    return dict(n=len(rows), delivered=len(winners), efficient=sum(r["efficient"] for r in rows),
                actions=sum(r["actions"] for r in rows), first_delivered=sum(r["first_delivered"] for r in rows),
                first_site=dict(Counter(r["first_site"] for r in rows)),
                first_edit=dict(Counter(r["first_edit"] for r in rows)),
                first_method=dict(Counter(r["first_method"] for r in rows)),
                product=dict(Counter(r["product"] for r in rows)),
                routes=dict(Counter(r["route"] for r in rows)),
                delivered_fixed_path_flipped=sum(r["delivered_flipping_only_availability"] for r in rows),
                terminal=dict(Counter(r["terminal"] for r in rows)), work=total,
                success_floor=minimum, success_excess=extra, failed_work=lost)


def tabulate(rows):
    matched = list(quartets(rows))
    patterns = Counter(tuple(t[a]["route"] for a in ARMS) for t in matched)
    comparisons = {}
    for a, b in combinations(ARMS, 2):
        both = [t for t in matched if t[a]["delivered"] and t[b]["delivered"]]
        left = [t for t in matched if t[a]["delivered"] and not t[b]["delivered"]]
        right = [t for t in matched if t[b]["delivered"] and not t[a]["delivered"]]
        transitions = Counter((t[a]["route"], t[b]["route"]) for t in matched)
        comparisons[a+"_to_"+b] = dict(left_only=len(left), right_only=len(right), both=len(both),
                                      neither=len(matched)-len(left)-len(right)-len(both),
                                      net=len(right)-len(left),
                                      routes=[dict(left=x, right=y, n=v)
                                              for (x,y),v in sorted(transitions.items())],
                                      both_work={arm: sum(t[arm]["work"] for t in both) for arm in (a, b)})
    w = comparisons["note_keep_to_note_expired"]["net"]
    f = comparisons["facts_keep_to_facts_expired"]["net"]
    return dict(states=len(matched), catalog_work_per_arm=768*len(matched),
                prior_work_per_arm=12288*len(matched), difference_in_nets=w-f,
                arms={a: _metrics([t[a] for t in matched]) for a in ARMS}, comparisons=comparisons,
                patterns=[dict(zip(ARMS, p), n=n) for p, n in sorted(patterns.items())])


def stratify(items, stats):
    groups = defaultdict(list, stable=[], changed=[])
    blocks = defaultdict(dict)
    for r in items:
        s = "stable" if r["goal"] == "neither" else "changed"
        order = r["order"].split("-")
        earlier = "W_keep_first" if order.index("note_keep") < order.index("note_expired") else "W_expired_first"
        first_f = "F_keep_first" if order.index("facts_keep") < order.index("facts_expired") else "F_expired_first"
        blocks[r["group"], r["arm"]][r["goal"]] = r
        for key in (s, f'{s}_h{r["history"]}', f'{s}_w{r["width"]}', f'{s}_{r["order"]}',
                    f'{s}_{earlier}', f'{s}_{first_f}', "side_"+r["goal"]):
            groups[key].append(r)
    by_history = Counter()
    for row in stats["changed"]:
        by_history[row["owner"]] += row["delta"]
    profiles = {a: Counter() for a in ARMS}
    for (_, arm), b in blocks.items():
        if set(b) != {"neither", "east", "west"}:
            raise ValueError("Missing opposite goal")
        opposite = b["east"]["delivered"] and b["west"]["delivered"]
        profile = profiles[arm]
        profile["menus"] += 1
        profile["both_changes"] += int(opposite)
        profile["all_three"] += int(opposite and b["neither"]["delivered"])
        profile["all_optimal"] += int(all(r["efficient"] for r in b.values()))
        profile["old_product_all"] += int(all(r["submitted"] == "neither" for r in b.values()))
    strata = {key: tabulate(rows) for key, rows in groups.items()}
    if strata["changed"]["comparisons"]["note_keep_to_note_expired"]["net"] != stats["registered"]["net"]:
        raise ValueError("Profile and registered counts disagree")
    return dict(strata=strata, blocks=profiles,
                owners={str(h): dict(net=n, omitting=stats["registered"]["net"]-n)
                        for h, n in by_history.items()})


def width_rates(items):
    """Compute one mean difference per side and owner before weighting histories equally."""
    changed = [r for r in items if r["goal"] != "neither"]
    present = sorted({r["history"] for r in changed})
    rates = {}
    for arm in ARMS:
        by_arm = [r for r in changed if r["arm"] == arm]
        measures = {}
        for route in ("rebuilt_old", "direct_rejected", "direct_empty", "rebuilt_success"):
            def count(rows):
                return dict(n=len(rows), events=sum(r["route"] == route for r in rows))

            owners = {}
            for h in present:
                both = {}
                for side in ("east", "west"):
                    rows = [r for r in by_arm if r["history"] == h and r["goal"] == side]
                    low = count([r for r in rows if r["width"] <= 2])
                    high = count([r for r in rows if r["width"] >= 3])
                    if len({r["width"] for r in rows}) != 3 or not low["n"] or not high["n"]:
                        raise ValueError("Unbalanced width split")
                    gap = high["events"]/high["n"] - low["events"]/low["n"]
                    both[side] = dict(low=low, high=high, difference=gap)
                owners[str(h)] = dict(**both, mean=(both["east"]["difference"]+both["west"]["difference"])/2)
            gaps = [r["mean"] for r in owners.values()]
            measures[route] = dict(owners=owners, positive=sum(d > 0 for d in gaps),
                                   negative=sum(d < 0 for d in gaps), zero=gaps.count(0),
                                   mean=sum(gaps)/len(gaps) if gaps else None,
                                   levels={str(w): count([r for r in by_arm if r["width"] == w])
                                           for w in range(1,5)})
        rates[arm] = measures
    return dict(comparison="3-4 minus 1-2", eligible=present,
                missing=sorted(set(range(1, OWNERS+1))-set(present)), rates=rates)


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


def derive(source, output):
    plan = load(source/"plan.json")
    ledger = load(source/"model-decisions.json")
    rows, stats, lessons = restore(plan, load(source/"actions.json"), ledger)
    items = list(details(plan, rows))
    save(output/"scores.json", stats)
    save(output/"learning.json", lessons)
    save(output/"strata.json", stratify(items, stats))
    save(output/"costs.json", costs(plan, ledger))
    save(output/"widths.json", width_rates(items))
    save(output/"paths.json", {r["slot"]: r["outcome"] for r in rows})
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
