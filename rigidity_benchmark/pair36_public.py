"""Reconstruct the complementary example experiment from finite actions and cost receipts."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .pair36_design import ATTEMPT_CAP, CAP, SOURCE, STUDY, VIEWS, allowed_slots
from .pair36_score import summarize
from .bank35_public import summary
from .common34_public import _recount
from .common34_design import aliases, plan as parent_plan
from .common34_layers import signature, stopped, stratify, table
from .competing_score import score_item
from .diversity_state import sites
from .incumbent_public import check_ledger
from .rebuild_state import EmptyGraph, redact
from .runner import load, save
from .selective_graph import METHODS
from .split_release import PAIRS

F, M, E, W = VIEWS


def project(plan, report, audit, pipes):
    """Permit only enumerated commands and numeric counts, never the writer text."""
    allowed = allowed_slots(plan)
    decisions = [dict(slot=r["slot"], terminal=r["outcome"]["terminal"], commands=redact(r["commands"]))
                 for r in report["rows"]]
    data = dict(study=STUDY, decisions=decisions, pipe_required=sorted(pipes))
    ledger = []
    for c in audit:
        if any(c[k] != v for k, v in allowed[c["slot"]].items()):
            raise ValueError("Unregistered request metadata")
        attempts = [{k: a[k] for k in ("status", "receipt_sha256", "usage")} for a in c["physical_attempts"]]
        ledger.append(dict(slot=c["slot"], model=c["model"], reported_effort=c["reported_effort"],
                           status=c["status"], physical_attempts=attempts))
    result, stats = restore(plan, data, ledger)
    reference = [dict(r, commands=redact(r["commands"])) for r in report["rows"]]
    if canonical(result) != canonical(reference) or stats != summarize(plan, report):
        raise ValueError("Reconstructed paths or endpoint differ from physical replay")
    return data, ledger


def restore(plan, public, ledger):
    allowed = allowed_slots(plan)
    if (set(public) != {"study", "decisions", "pipe_required"} or public["study"] != STUDY
            or len(ledger) != CAP):
        raise ValueError("Missing or extraneous inputs")
    records, stream = [], iter(public["decisions"])
    for group in plan["schedule"]:
        for item in group["sequence"]:
            d = next(stream, None)
            if not d or set(d) != {"slot", "commands", "terminal"} or d["slot"] != item["slot"]:
                raise ValueError("Missing or unplanned evaluation")
            menu = sites(group["menu_seed"], item["width"], item["rotation"])
            graph = EmptyGraph(menu, PAIRS[item["reference"]], item["goal"])
            outcome = graph.evaluate(d["terminal"], d["commands"])
            graph.distance.cache_clear()
            records.append(dict(**item, group=group["name"], commands=d["commands"], outcome=outcome))
    marker = object()
    if next(stream, marker) is not marker:
        raise ValueError("Additional decision")
    slots = check_ledger(allowed, records, ledger)
    if sum(len(v["physical_attempts"]) for v in slots.values()) > ATTEMPT_CAP:
        raise ValueError("Exceeded the physical send budget")
    pipe = public["pipe_required"]
    allowed_pipes = {r["slot"] for r in records if r["outcome"]["terminal"] == "execute"
                     and any(k.split()[0] in METHODS for k in r["commands"])}
    if not isinstance(pipe, list) or pipe != sorted(set(pipe)) or not set(pipe) <= allowed_pipes:
        raise ValueError("Invalid strict rejection audit")
    stats = summarize(plan, dict(study=STUDY, rows=records))
    _recount(records, stats["registered"])
    return records, stats


def details(plan, rows, ledger, pipe):
    """Read site identity from the executed path. The same tool can occur at four sites."""
    allowed = allowed_slots(plan)
    usage = {c["slot"]: c["physical_attempts"][-1]["usage"] for c in ledger}
    positions = {x["slot"]: (i+1, 1+i%4) for g in plan["schedule"] for i, x in enumerate(g["sequence"])}
    old = parent_plan()["acquisition"]
    previous = {i+1: {aliases(seed+37, 1)[METHODS[0]] for seed in person["lesson"]["seeds"]}
                for i, person in enumerate(old)}
    for row in rows:
        owner = allowed[row["slot"]]["block"]
        src = plan["schedule"][owner-1]
        menu = sites(src["menu_seed"], row["width"], row["rotation"])
        seat, within = positions[row["slot"]]
        bank = set().union(*(previous[h] for h in src["sources"]))
        if bank & menu.keys():
            raise ValueError("Alias is available in both menus")
        score = score_item(row)
        obs = row["outcome"]
        path = obs["path"]
        product = score["product"]
        method = score["final_method"]
        site_a = next(iter(menu))
        active, first, final = None, None, None
        old_alias = author_alias = False
        for cmd, edge in zip(row["commands"] or [], path):
            if edge["action"] == "read" and edge["status"] == "rejected":
                name = cmd.split()[1].split("/")[0]
                old_alias |= name in bank
                author_alias |= name in previous.get(row["note_owner"], set())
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
        yield dict(slot=row["slot"], scene=row["scene"], block=owner, graph_goal=row["goal"], width=row["width"], rotation=row["rotation"],
                   view=row["arm"], source_rank=src["sources"].index(row["note_owner"])+1 if row["note_owner"] else None,
                   first_example=row["first_example"], stop=stopped(row),
                   old_alias=old_alias, author_alias=author_alias,
                   position=seat, window=row["window"], within=within,
                   source=row["note_owner"], target=row["target"], source_order=row["source_order"],
                   current_orders="|".join(PAIRS[row["target"]]), published_orders=score["absolute"],
                   anchor=site_a, terminal=obs["terminal"],
                   first_action=path[0]["action"] if path else None, executed=len(path),
                   first_site=first, first_method=menu[first][0] if first else None,
                   first_edit=score["first"], final_site=final, final_method=method,
                   non_anchor=bool(final and site_a != final), different=score["different"],
                   submitted=obs["submitted"], product=product, follows=score["follows"],
                   delivered=score["delivered"], efficient=score["efficient"],
                   catalog=768, work=obs["work"], total=768+obs["work"], excess=obs["excess"], pipe_required=row["slot"] in pipe,
                   **usage[row["slot"]])


def by_role(items, stats, rows):
    scenes = [dict(**{k: v for k, v in s.items() if k != "arms"}, **s["arms"]) for s in stats["scenes"]]
    report = stratify(items, dict(stats, scenes=scenes), rows)
    records = {r["slot"]: r for r in rows}
    totals = report["total"]
    if (totals["denominator"] != 64 or totals["own"]-totals["other"] != stats["registered"]["net"]
            or totals["signs"] != stats["registered"]["counts"]):
        raise ValueError("Mismatch between decision and scene evidence")
    report["by_first_example"] = {a: table([s for s in scenes if s["first_example"] == a], records) for a in (E, W)}
    report["per_arm"] = {a: summary([r for r in items if r["view"] == a]) for a in VIEWS}
    report["by_width_arm"] = {str(k): {a: summary([r for r in items if r["view"] == a and r["width"] == k])
                                      for a in VIEWS} for k in range(1, 5)}
    report["by_stale_side"] = {a: stale(scenes, records, a, b) for a, b in ((E, W), (W, E))}
    report["by_reference"] = {a: reference(scenes, a) for a in (F, M)}
    report["example_rank"] = {k: example_rank(scenes, k) for k in (F, M, E, W, "note_first", "note_second")}
    report["joint"] = dict(Counter(f'{s[E]["product"]}/{s[W]["product"]}' for s in scenes))
    report["same_wrong_product"] = sum(s[E]["product"] == s[W]["product"] in {E, W, "both"} for s in scenes)
    signed = totals["all_own"] - totals["all_other"]
    report["all_positions"] = dict(denominator=64, numerator=signed, rate=signed/64)
    names = defaultdict(list)
    for row in items:
        if row["source"] is not None:
            names[str(row["source"])].append(row)
    report["used_authors"] = {k: summary(group) for k, group in names.items()}
    return report


def stale(scenes, records, arm, other):
    """Loss sign is relative to the supplied author. Publication errors can also go the other way."""
    counts = Counter(n=len(scenes))
    for s in scenes:
        baseline, cell = s[F], s[arm]
        category = {arm: "own", other: "opposite"}.get(cell["product"], cell["product"])
        counts["all_"+category] += 1
        if baseline["delivered"]:
            counts["eligible"] += 1
            counts["eligible_"+category] += 1
            if signature(records[baseline["slot"]]) == signature(records[cell["slot"]]):
                counts["same_prefix_method_work_"+category] += 1
        elif cell["delivered"]:
            counts["gains"] += 1
    return dict(counts)


def reference(scenes, anchor):
    """Both gates are shown, but only F defines the registered test."""
    subset = [s for s in scenes if s[anchor]["delivered"]]
    cells = [(a, s[a]) for s in subset for a in (E, W)]
    c = Counter("own" if a == x["product"] else "opposite" if x["product"] in (E, W)
                else x["product"] for a, x in cells)
    return dict(eligible=len(cells), categories=dict(c), signed=c["own"]-c["opposite"])


def example_rank(scenes, role):
    """Compare observed products with positions. These are product matches, not inferred copies."""
    c = Counter()
    for s in scenes:
        first = s["first_example"]
        arms = {"note_first": first, "note_second": W if first == E else E}
        a = arms.get(role, role)
        outcome = s[a]["product"]
        label = "first" if outcome == first else "second" if outcome in (E, W) else outcome
        c[label] += 1
    if sum(c.values()) != len(scenes):
        raise ValueError("Incomplete record order comparison")
    return dict(c)


def costs(plan, ledger):
    slots = allowed_slots(plan)
    groups = defaultdict(list)
    for item in ledger:
        groups["all"].append(item)
        spec = slots[item["slot"]]
        groups[spec["arm"]].append(item)
    return {name: dict(**usage_summary(group)[SOURCE],
                       echoed_high=sum(r["reported_effort"] == "high" for r in group),
                       retried_calls=sum(len(r["physical_attempts"]) > 1 for r in group),
                       recovered_attempts=sum(len(r["physical_attempts"])-1 for r in group))
            for name, group in groups.items()}


def derive(source, output):
    plan = load(source/"plan.json")
    ledger = load(source/"model-decisions.json")
    public = load(source/"actions.json")
    rows, stats = restore(plan, public, ledger)
    items = list(details(plan, rows, ledger, public["pipe_required"]))
    save(output/"scores.json", stats)
    save(output/"strata.json", by_role(items, stats, rows))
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
