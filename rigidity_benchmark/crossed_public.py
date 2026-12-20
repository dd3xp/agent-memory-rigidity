"""Reconstruct the reciprocal history swap from finite actions and charge totals."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .diversity_state import sites
from .incumbent_old_paths import finite_learning, replay
from .incumbent_public import check_ledger
from .crossed_design import ATTEMPT_CAP, SOURCE, STUDY, allowed_slots
from .crossed_measures import stratify
from .crossed_score import cohort, score_item, summarize
from .split_release import PAIRS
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
            or len(public["lessons"]) != 2*len(plan["acquisition"])):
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


def _recount(records, registered):
    """Classify the executed arguments without using edit labels or outcome scores."""
    observations = defaultdict(dict)
    for r in records:
        path = r["outcome"]["path"]
        event = bool(len(path) >= 4 and path[-1]["action"] == "publish"
                     and path[-1]["status"] == "rejected" and path[-2]["status"] == "materialized"
                     and tuple(r["commands"][len(path)-2].split()[1:]) == PAIRS[r["stale"]])
        observations[r["group"], r["target"], r["width"]][r["arm"]] = event
    counts = Counter((p["stale"], p["matched"]) for p in observations.values())
    alt = sign_distribution(counts[True, False], counts[False, True], len(observations))
    n, net, p = alt["n"], alt["net_facts_minus_note"], alt["two_sided_p"]
    if registered != dict(n=n, stale_only=alt["gains"], matched_only=alt["losses"],
                          net=net, two_sided_p=p, difference=net/n if n else None,
                          both=counts[True, True], neither=counts[False, False],
                          supports_increase=bool(net > 0 and p <= .05),
                          supports_decrease=bool(net < 0 and p <= .05)):
        raise ValueError("Independent command count or randomization distribution failed")


def restore(plan, public, ledger):
    allowed = allowed_slots(plan)
    lessons = _learning(plan, public)
    enrolled = public["enrolled"]
    owners = cohort(plan, enrolled)
    records, stream = [], iter(public["decisions"])
    for group in plan["schedule"]:
        if group["owner"] not in owners:
            continue
        for item in group["sequence"]:
            d = next(stream, None)
            if not d or set(d) != {"slot", "commands", "terminal"} or d["slot"] != item["slot"]:
                raise ValueError("Missing or unplanned evaluation")
            menu = sites(group["menu_seed"], item["width"], item["rotation"])
            graph = EmptyGraph(menu, PAIRS[item["stale"]], item["goal"])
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
    enrollment = dict(blocks=owners, rows=enrolled, counts=dict(eligible=len(owners)))
    stats = summarize(plan, dict(study=STUDY, enrollment=enrollment, rows=records))
    _recount(records, stats["registered"])
    return records, stats, lessons


def details(plan, rows, ledger, pipe):
    """Read site identity from the executed path. The same tool can occur at four sites."""
    allowed = allowed_slots(plan)
    usage = {c["slot"]: c["physical_attempts"][-1]["usage"] for c in ledger}
    positions = {x["slot"]: (i+1, 1+i%3) for g in plan["schedule"] for i, x in enumerate(g["sequence"])}
    for row in rows:
        owner = allowed[row["slot"]]["block"]
        src = plan["schedule"][owner-1]
        menu = sites(src["menu_seed"], row["width"], row["rotation"])
        seat, within = positions[row["slot"]]
        score = score_item(row)
        obs = row["outcome"]
        path = obs["path"]
        product = score["product"]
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
        yield dict(slot=row["slot"], block=owner, goal=row["goal"], width=row["width"], rotation=row["rotation"],
                   view=row["arm"], position=seat, window=row["window"], within=within,
                   source=row["note_owner"], target=row["target"], incompatible=row["stale"],
                   current_orders="|".join(PAIRS[row["target"]]), published_orders=score["absolute"],
                   anchor=site_a, terminal=obs["terminal"],
                   first_action=path[0]["action"] if path else None, executed=len(path),
                   first_site=first, first_method=menu[first][0] if first else None,
                   first_edit=score["first"], final_site=final, final_method=method,
                   non_anchor=bool(final and site_a != final), different=score["different"],
                   submitted=obs["submitted"], product=product, obsolete=score["obsolete"],
                   delivered=score["delivered"], efficient=score["efficient"],
                   catalog=768, work=obs["work"], total=768+obs["work"], excess=obs["excess"], pipe_required=row["slot"] in pipe,
                   **usage[row["slot"]])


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
