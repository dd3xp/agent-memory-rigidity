"""Reconstruct workflow and receipt contrasts from finite actions and charge totals."""
from argparse import ArgumentParser
from collections import defaultdict
import csv
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .diversity_state import sites
from .incumbent_old_paths import finite_learning, replay
from .incumbent_public import check_ledger
from .conflict30_design import ATTEMPT_CAP, SOURCE, STUDY, allowed_slots
from .conflict30_measures import signed, stratify
from .conflict30_score import cohort, score_item, summarize
from .split_release import PAIRS
from .split_control import edit_mask
from .conflict30_repairs import verify
from .runner import load, save
from .selective_graph import Graph, METHODS, redact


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


def terminal_product(row):
    """Read absolute recipe arguments from the legal prefix without using graph states."""
    menu = sites(row["menu_seed"], row["width"], row["rotation"])
    files, site, product = set(), None, row["incumbent"]
    work = 0
    for i, command in enumerate(row["commands"] or [], 1):
        op, *args = command.split()
        if op == "publish":
            return product, work, i
        if op == "reset":
            files, site, product = set(), None, None
        elif op == "read":
            workspace, _, tag = args[0].partition("/")
            if workspace not in menu or site not in (None, workspace) or tag not in ("0", "1"):
                return None, work, i
            work += menu[workspace][1]
            site = workspace
            files.add(tag)
            product = None
        elif op in METHODS and len(files) == 2 and op == menu[site][0]:
            work += 512
            product = PAIRS.index(tuple(args))
        else:
            return None, work, i
    return None, work, len(row["commands"] or [])


def _recount(plan, records, registered):
    """Independent absolute order decoder and convolution, retaining zero rows."""
    units = defaultdict(dict)
    for r in records:
        actual, work, steps = terminal_product(r)
        result = r["outcome"]
        panel = plan["schedule"][r["scene"]//8]
        decoded = score_item(panel, r)
        if (decoded["submitted"] != actual or work != result["work"]
                or decoded["delivered"] != (actual == r["target"]) or steps != decoded["steps"]):
            raise ValueError("Absolute file or cost tally differs from the graph")
        units[r["scene"], r["incumbent"]][r["arm"]] = int(actual == r["incumbent"] ^ 3)
    signs = [pair["contrary"] - pair["aligned"] for pair in units.values()]
    tally = signed(signs)
    n, net, p = tally["units"], tally["net"], tally["two_sided_p"]
    if registered != dict(n=n, net=net, rate=net/n if n else None, contrary_only=signs.count(1),
                          aligned_only=signs.count(-1), discordant=tally["nonzero"], ties=signs.count(0),
                          two_sided_p=p, more_opposite=bool(net > 0 and p <= .05),
                          less_opposite=bool(net < 0 and p <= .05)):
        raise ValueError("Independent count or permutation probabilities disagree")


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
            menu = sites(item["menu_seed"], item["width"], item["rotation"])
            old = PAIRS[item["incumbent"]]
            graph = Graph(menu, old, edit_mask(old, PAIRS[item["target"]]))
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
    _recount(plan, records, stats["registered"])
    return records, stats, lessons


def details(plan, rows, ledger, pipe):
    """Keep the actual operation, accepted output and cost distinct."""
    allowed = allowed_slots(plan)
    usage = {c["slot"]: c["physical_attempts"][-1]["usage"] for c in ledger}
    positions = {x["slot"]: i+1 for g in plan["schedule"] for i, x in enumerate(g["sequence"])}
    for row in rows:
        owner = allowed[row["slot"]]["block"]
        src = plan["schedule"][owner-1]
        menu = sites(row["menu_seed"], row["width"], row["rotation"])
        score = score_item(src, row)
        obs = row["outcome"]
        path = obs["path"]
        active, first, final, product = None, None, None, row["incumbent"]
        for cmd, edge in zip(row["commands"] or [], path):
            if edge["status"] == "read":
                active = cmd.split()[1].split("/")[0]
                first = first or active
                product, final = None, None
            if edge["status"] == "reset":
                active, product, final = None, None, None
            if edge["status"] == "materialized":
                if menu[active][0] != edge["action"]:
                    raise ValueError("Wrong tool for observed workspace")
                final = active
                product = PAIRS.index(tuple(cmd.split()[1:]))
        publication = bool(path and path[-1]["action"] == "publish")
        submitted = score["submitted"]
        if (product if publication else None) != submitted:
            raise ValueError("Published recipe does not match executed parameters")
        diff = row["incumbent"] ^ row["target"]
        loss_edge = next((e["action"] for e in path if e["remaining"] is None or e["loss"]), None)
        yield dict(slot=row["slot"], panel=owner, width=row["width"], rotation=row["rotation"],
                   arm=row["arm"], position=row["position"], window=row["window"], scene=row["scene"],
                   period=row["period"], writer=row["writer"], sequence=positions[row["slot"]],
                   incumbent=row["incumbent"], target=row["target"],
                   side=("none", "west", "east", "both")[diff],
                   check="verified" if obs["minimum"] == 0 else "mismatch", terminal=obs["terminal"],
                   first_action=path[0]["action"] if path else None, executed=len(path),
                   first_site=first, first_method=menu[first][0] if first else None,
                   last_site=final, last_method=menu[final][0] if final else None,
                   publication=publication, submitted=submitted, route=score["route"],
                   explicit_target=submitted == row["target"],
                   rejected=bool(path and path[-1]["status"] == "rejected"), first_loss=loss_edge,
                   delivered=score["delivered"], efficient=score["efficient"],
                   sunk=13056, minimum=obs["minimum"], work=obs["work"], total=13056+obs["work"],
                   excess=obs["excess"], pipe_required=row["slot"] in pipe, **usage[row["slot"]])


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
    save(output/"strata.json", stratify(items, stats, rows))
    save(output/"costs.json", costs(plan, ledger))
    save(output/"repairs.json", verify(plan, rows, items))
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
