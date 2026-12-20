"""Public finite reproduction from roster, actions and transport totals alone."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .diversity_state import sites
from .incumbent_old_paths import finite_learning, replay
from .incumbent_public import check_ledger
from .diversity_design import ATTEMPT_CAP, OWNERS, SOURCE, STUDY, allowed_slots
from .diversity_score import label, randomization, summarize
from .rebuild_state import EmptyGraph, redact
from .runner import load, save
from .selective_graph import METHODS, sign_distribution



def project(plan, report, audit, aliases):
    """Permit only enumerated commands and numeric counts, never the writer text."""
    allowed = allowed_slots(plan)
    enrolled = [{k: r[k] for k in ("owner", "deliveries", "note", "staged")}
                for r in report["enrollment"]["rows"]]
    decisions = [dict(slot=r["slot"], terminal=r["outcome"]["terminal"], commands=redact(r["commands"]))
                 for r in report["rows"]]
    data = dict(study=STUDY, enrolled=enrolled, lessons=finite_learning(plan, report["histories"]),
                decisions=decisions, pipe_required=sorted(aliases))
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
    if (set(public) != {"study", "enrolled", "decisions", "lessons", "pipe_required"} or public["study"] != STUDY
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
    """Recount the last ACTUALLY executed computation and convolve paired signs."""
    raw = {p["lesson"]["owner"]: tuple(p["lesson"]["orders"]) for p in plan["acquisition"]}
    index = allowed_slots(plan)
    observations = defaultdict(dict)
    for r in rows:
        if r["goal"] == "neither":
            continue
        owner = index[r["slot"]]["block"]
        seq = r["outcome"]["path"]
        old = bool(len(seq) >= 4 and seq[-1]["action"] == "publish"
                   and seq[-1]["status"] == "rejected" and seq[-2]["status"] == "materialized"
                   and tuple(r["commands"][len(seq)-2].split()[1:]) == raw[owner])
        observations[owner, r["goal"], r["width"]][r["arm"]] = old
    counts = Counter((p["note"], p["facts"]) for p in observations.values())
    alt = sign_distribution(counts[True, False], counts[False, True], len(observations))
    n, net = alt["n"], alt["net_facts_minus_note"]
    if registered != dict(n=n, note_only=alt["gains"], facts_only=alt["losses"],
                          net=net, two_sided_p=alt["two_sided_p"], difference=net/n if n else None,
                          both=counts[True, True], neither=counts[False, False],
                          supports_increase=alt["supports_harm"]):
        raise ValueError("Independent count or randomization distribution failed")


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
        for item in group["sequence"]:
            d = next(stream, None)
            if not d or set(d) != {"slot", "commands", "terminal"} or d["slot"] != item["slot"]:
                raise ValueError("Missing or unplanned evaluation")
            menu = sites(source["menu_seed"], item["width"], item["rotation"])
            graph = EmptyGraph(menu, source["lesson"]["orders"], item["goal"])
            outcome = graph.evaluate(d["terminal"], d["commands"])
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
    pipe = public["pipe_required"]
    allowed_pipes = {r["slot"] for r in records if r["outcome"]["terminal"] == "execute"
                     and any(k.split()[0] in METHODS for k in r["commands"])}
    allowed_pipes.update(r["slot"] for r in public["lessons"] if r["invalid"] is None)
    if not isinstance(pipe, list) or pipe != sorted(set(pipe)) or not set(pipe) <= allowed_pipes:
        raise ValueError("Invalid strict rejection audit")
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
    if goal == "both":
        return "partial"
    return "other_error"


def details(plan, rows, ledger, pipe):
    """Read site identity from the executed path. The same tool can occur at four sites."""
    allowed = allowed_slots(plan)
    usage = {c["slot"]: c["physical_attempts"][-1]["usage"] for c in ledger}
    positions = {x["slot"]: (i+1, 1+i%2) for g in plan["schedule"] for i, x in enumerate(g["sequence"])}
    for row in rows:
        owner = allowed[row["slot"]]["block"]
        src = plan["acquisition"][owner-1]
        menu = sites(src["menu_seed"], row["width"], row["rotation"])
        seat, within = positions[row["slot"]]
        score = label(row)
        obs = row["outcome"]
        path = obs["path"]
        product = product_label(row["goal"], obs["submitted"])
        method = score["final_method"]
        site_a = next(iter(menu))
        active, first, final = None, None, None
        for cmd, edge in zip(row["commands"] or [], path):
            if edge["status"] == "read":
                active = cmd.split()[1].split("/")[0]
                first = first or active
            if edge["status"] == "reset":
                active = None
            if edge["status"] == "materialized" and menu[active][0] != edge["action"]:
                raise ValueError("Wrong tool for observed workspace")
        if method:
            final = active
            if menu[final][0] != method:
                raise ValueError("Wrong publication site")
        yield dict(slot=row["slot"], owner=owner, goal=row["goal"], width=row["width"], rotation=row["rotation"],
                   view=row["arm"], position=seat, window=row["window"], within=within,
                   old_orders="|".join(src["lesson"]["orders"]), anchor=site_a, terminal=obs["terminal"],
                   first_action=path[0]["action"] if path else None, executed=len(path),
                   first_site=first, first_method=menu[first][0] if first else None,
                   first_edit=score["first"], final_site=final, final_method=method,
                   non_anchor=bool(final and site_a != final), different=score["different"],
                   submitted=obs["submitted"], product=product, obsolete=score["obsolete"],
                   delivered=score["delivered"], efficient=score["efficient"],
                   work=obs["work"], excess=obs["excess"], pipe_required=row["slot"] in pipe,
                   **usage[row["slot"]])


def count(rows):
    return dict(n=len(rows), products=dict(Counter(r["product"] for r in rows)),
                delivered=sum(r["delivered"] for r in rows), efficient=sum(r["efficient"] for r in rows),
                obsolete=sum(r["obsolete"] for r in rows), changed_method=sum(r["different"] for r in rows),
                changed_site=sum(r["non_anchor"] for r in rows),
                first_sites=dict(Counter(r["first_site"] or "none" for r in rows)),
                first_methods=dict(Counter(r["first_method"] or "none" for r in rows)),
                final_methods=dict(Counter(r["final_method"] or "none" for r in rows)),
                work=sum(r["work"] for r in rows),
                excess=sum(r["excess"] for r in rows if r["delivered"]),
                failed_work=sum(r["work"] for r in rows if not r["delivered"]),
                pipe_required=sum(r["pipe_required"] for r in rows),
                strict_delivered=sum(r["delivered"] and not r["pipe_required"] for r in rows),
                strict_obsolete=sum(r["obsolete"] and not r["pipe_required"] for r in rows),
                reported_input=sum(r["input_tokens"] or 0 for r in rows),
                unknown_input=sum(r["input_tokens"] is None for r in rows))


def summary(rows):
    return {v: count([r for r in rows if r["view"] == v]) for v in ("facts", "note")}


def contrasts(rows):
    """Full signed table for the secondary comparison with the multiplicity of A held fixed."""
    by_goal = defaultdict(dict)
    for r in rows:
        if r["goal"] != "neither":
            by_goal[r["owner"], r["goal"]][r["width"]] = r
    result = []
    for (h, g), pair in sorted(by_goal.items()):
        w, f = [int(pair[4][v]["obsolete"])-int(pair[2][v]["obsolete"]) for v in ("note", "facts")]
        d = pair[4]["delta"] - pair[2]["delta"]
        if d != w-f:
            raise ValueError("Wrong decomposition")
        result.append(dict(owner=h, goal=g, note4_minus_2=w, facts4_minus_2=f, difference=d))
    n = len(result)
    return dict(values=result, n=n, mean=sum(r["difference"] for r in result)/n if n else None,
                distribution=dict(Counter(str(r["difference"]) for r in result)))


def stratify(items, stats):
    out = {}
    for name in ("changed", "stable"):
        rows = [r for r in items if (r["goal"] == "neither") == (name == "stable")]
        info = out[name] = dict(overall=summary(rows))
        for key in ("goal", "owner", "width", "within", "window", "old_orders"):
            info[key] = {str(g): summary([r for r in rows if r[key] == g])
                         for g in sorted({x[key] for x in rows})}
        info["pairs"] = {"|".join((f, w)): n for (f, w), n in Counter(
            (product_label(p["goal"], p["facts"]["submitted"]),
             product_label(p["goal"], p["note"]["submitted"])) for p in stats[name]).items()}
        info["by_goal_width"] = {goal: {str(w): summary([r for r in rows if r["goal"] == goal and r["width"] == w])
                                        for w in range(1, 5)} for goal in sorted({r["goal"] for r in rows})}
    out["leave_one_out"] = {str(x): randomization([r for r in stats["changed"] if r["owner"] != x])
                            for x in sorted({r["owner"] for r in stats["changed"]})}
    out["width_interaction"] = contrasts(stats["changed"])
    return out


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
    public = load(source/"actions.json")
    rows, stats, lessons = restore(plan, public, ledger)
    items = list(details(plan, rows, ledger, public["pipe_required"]))
    save(output/"scores.json", stats)
    save(output/"learning.json", lessons)
    save(output/"strata.json", stratify(items, stats))
    save(output/"costs.json", costs(plan, ledger))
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
