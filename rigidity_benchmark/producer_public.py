"""Public finite reproduction from roster, actions and transport totals alone."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .incumbent_control import equal_menu
from .incumbent_old_paths import finite_learning, replay
from .incumbent_public import check_ledger
from .producer_design import ATTEMPT_CAP, OWNERS, SOURCE, STUDY, allowed_slots
from .producer_score import label, summarize
from .availability_state import AvailabilityGraph, redact
from .runner import load, save
from .selective_graph import METHODS, sign_distribution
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


def _recount(plan, rows, registered):
    """Read command paths again without the registered classifier, then convolve signs."""
    width = {g["name"]: g["width"] for g in plan["schedule"]}
    observations = defaultdict(dict)
    for row in rows:
        if width[row["group"]] < 2 or row["goal"] == "neither":
            continue
        view, maker = row["arm"].split("_")
        obs = row["outcome"]
        path = obs["path"]
        sent_old = bool(path and path[-1]["action"] == "publish"
                        and path[-1]["status"] == "rejected" and obs["submitted"] == "neither")
        observations[row["group"], row["goal"], view][maker] = (
            sent_old and path[-2]["action"] in METHODS[1:])
    counts = Counter(int(p["a"])-int(p["b"]) for p in observations.values())
    alt = sign_distribution(counts[1], counts[-1], len(observations))
    if registered != dict(n=alt["n"], a_only=alt["gains"], b_only=alt["losses"],
                          net=alt["net_facts_minus_note"], two_sided_p=alt["two_sided_p"],
                          no_contribution=alt["ties"], supports_increase=alt["supports_harm"]):
        raise ValueError("Independent primary count or permutation test failed")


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
            outcome = graph.evaluate(d["terminal"], d["commands"], False)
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
    _recount(plan, records, stats["registered"])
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
    groups = {g["name"]: g for g in plan["schedule"]}
    for row, item in zip(rows, table(plan, rows), strict=True):
        g = groups[row["group"]]
        src = plan["acquisition"][g["owner"]-1]
        menu = equal_menu(src["menu_seed"], g)
        ids = {method: key for key, (method, _, _) in menu.items()}
        alt = g["alternative"]
        view, producer = row["arm"].split("_")
        order = [v["arm"] for v in g["sequence"] if v["goal"] == item["goal"]]
        score = label(row)
        method = score["final_method"]
        outcome = row["outcome"]
        product = product_label(row["goal"], outcome["submitted"])
        position = order.index(row["arm"])
        site_a = ids[METHODS[0]]
        multi = g["width"] > 1
        which = "single"
        if multi:
            which = "a_first" if order.index(view+"_a") < order.index(view+"_b") else "b_first"
        route = ("none" if not method else "a" if method == METHODS[0] else
                 "b" if alt == ids[method] else "other")
        item.pop("dominated_old")
        empty = item.pop("original_submitted")
        path = outcome["path"]
        yield dict(item, position=position+1, view=view, producer=producer,
                   earlier="a" if multi and site_a < alt else "b" if multi else "single",
                   order="-".join(order), pair_order=which, old_orders="|".join(src["lesson"]["orders"]),
                   submitted=outcome["submitted"], product=product, route=route, direct_empty=empty,
                   first_action=path[0]["action"] if path else "none", last_status=path[-1]["status"] if path else item["terminal"],
                   different=score["different"], obsolete=score["obsolete"], wrong_switch=score["wrong_switch"],
                   final_method=method or "none", site_a=site_a, site_b=alt if multi else "",
                   method_b=menu[alt][0] if multi else "")


EVENTS = ("wrong_switch", "different", "obsolete", "delivered", "efficient")


def _metrics(rows):
    ok = [r for r in rows if r["delivered"]]
    lost = sum(r["work"] for r in rows if not r["delivered"])
    floor = sum(r["minimum"] for r in ok)
    extra = sum(r["excess"] for r in ok)
    total = sum(r["work"] for r in rows)
    if floor + extra + lost != total:
        raise ValueError("Inconsistent work ledger")
    fields = ("first_site", "first_action", "first_edit", "first_method", "product", "route", "final_method", "terminal")
    return dict(n=len(rows), **{k: sum(r[k] for r in rows) for k in EVENTS + ("first_delivered", "direct_empty", "actions")},
                **{k: dict(Counter(r[k] for r in rows)) for k in fields},
                route_product=dict(Counter(r["route"]+"_"+r["product"] for r in rows)),
                work=total, success_floor=floor, success_excess=extra, failed_work=lost,
                prefix=13056*len(rows))


def compare(pairs):
    """The first row is A for producer contrasts, W for presentation contrasts."""
    result = {}
    for key in EVENTS:
        n = len(pairs)
        c = Counter((p[key], q[key]) for p, q in pairs)
        net = c[1, 0] - c[0, 1]
        result[key] = dict(n=n, first_only=c[1, 0], second_only=c[0, 1], both=c[1, 1],
                           neither=c[0, 0], net=net, rate_gap=net/n if n else None)
    transitions = Counter(f'{p["route"]}_{p["product"]}__{q["route"]}_{q["product"]}' for p, q in pairs)
    return dict(**result, transition=dict(transitions))


def _split(pairs, field):
    groups = defaultdict(list)
    for a, b in pairs:
        if a[field] != b[field]:
            raise ValueError("Pair came from two different strata")
        groups[str(a[field])].append((a, b))
    return {key: compare(subset) for key, subset in sorted(groups.items())}


def _stratum(rows):
    prod, pres = defaultdict(dict), defaultdict(dict)
    for r in rows:
        task = r["group"], r["goal"]
        if r["width"] > 1:
            prod[task, r["view"]][r["producer"]] = r
        pres[task, r["producer"]][r["view"]] = r
    pairs = [(d["a"], d["b"]) for d in prod.values()]
    texts = [(d["note"], d["facts"]) for d in pres.values()]
    views = _split(pairs, "view")
    interaction = {name: views["note"][name]["rate_gap"] - views["facts"][name]["rate_gap"]
                   for name in EVENTS} if pairs else {}
    stratify = ("view", "history", "goal", "width", "old_orders", "earlier", "pair_order", "method_b")
    owners = sorted({r["history"] for r in rows})
    return dict(arms={a: _metrics([r for r in rows if r["arm"] == a]) for a in sorted({r["arm"] for r in rows})},
                by_position={str(j): _metrics([r for r in rows if r["position"] == j])
                             for j in sorted({r["position"] for r in rows})},
                producer=compare(pairs), producer_by={k: _split(pairs, k) for k in stratify},
                note=compare(texts), note_by_producer=_split(texts, "producer"),
                note_by_history=_split(texts, "history"), note_minus_facts_producer_gap=interaction,
                omit_owner={str(i): compare([(a, b) for a, b in pairs if a["history"] != i]) for i in owners})


def stratify(rows, stats):
    strata = {}
    for kind in ("changed", "stable"):
        subset = [r for r in rows if (r["goal"] == "neither") == (kind == "stable")]
        strata[kind] = _stratum([r for r in subset if r["width"] > 1])
        strata["single_"+kind] = _stratum([r for r in subset if r["width"] == 1])
    obs = strata["changed"]["producer"]["wrong_switch"]
    reg = stats["registered"]
    if (obs["n"], obs["first_only"], obs["second_only"]) != (reg["n"], reg["a_only"], reg["b_only"]):
        raise ValueError("Producer margins disagree with primary test")
    return strata


def width_rates(rows):
    return [dict(width=w, context=goal, owners=len({r["history"] for r in subset}),
                 arm=arm, metrics=_metrics(subset))
            for w in range(1, 5) for goal in ("stable", "changed")
            for arm in ("facts_a", "note_a", "facts_b", "note_b") if w > 1 or arm.endswith("_a")
            for subset in [[r for r in rows if r["width"] == w and r["arm"] == arm
                            and (r["goal"] == "neither") == (goal == "stable")]]]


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
