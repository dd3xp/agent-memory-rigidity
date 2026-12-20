"""Descriptive follow-up across the same 54 v14 parents. No new experimental units."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.build_reuse import digest
from .repair_access_design import NOTES, SITES, STUDY
from .repair_access_report import load_rows, table_summary, write_csv
from .runner import load, save

CONDITIONS = ("original", "receipt", "verified", "open", "local")
OUTCOMES = ("repeat", "correct", "other")
SHARED = ("folder", "context_sha256", "note_sha256", "staged_sha256", "parent_sha256",
          "block", "current", "panel", "level", "workspace", "rejected_order", "actions_left", "method")


def from_trace(edge, spec):
    events = edge["result"]["trace"]
    first = next((e for e in events if e["status"] == "materialized"), None)
    if not first:
        return "other"
    if first["action"][1] == spec["rejected_order"]:
        return "repeat"
    return "correct" if events[-1]["status"] == "published" else "other"


def outcomes(plan, old, follow, rows):
    """Join by committed rejection state and history, never by presentation position."""
    schedule = {s["folder"]: s for s in plan["schedule"]}
    if len(rows) != SITES or len(schedule) != SITES or {r["folder"] for r in rows} != set(schedule):
        raise ValueError("Mismatched sites")
    for row in rows:
        name = row["folder"]
        spec, earlier = schedule[name], follow[name][0]
        parent = old[name]
        if (any(spec[k] != earlier[k] for k in SHARED)
                or spec["context_sha256"] != parent["recovery"]["pair"]["shared_sha256"]
                or spec["parent_sha256"] != parent["recovery"]["parent_sha256"]
                or row["history"] != spec["note_sha256"][:12]
                or any(row[k] != spec[k] for k in ("block", "panel", "level", "current"))):
            raise ValueError("Mismatched history or state")
        item = {k: row[k] for k in ("folder", "block", "panel", "current", "level", "history")}
        for note in NOTES:
            item[note+"_original"] = from_trace(parent["branches"]["outdated"]["finals"][note], spec)
            for cue in ("receipt", "verified"):
                key = note+"_"+cue
                item[key] = from_trace(follow[name][1][key], spec)
            for access in ("open", "local"):
                key = note+"_"+access
                entry = row[key]
                item[key] = "repeat" if entry["repeat"] else "correct" if entry["correct_delivery"] else "other"
        yield item


def counts(rows, note):
    totals = {c: dict(Counter(r[note+"_"+c] for r in rows)) for c in CONDITIONS}
    freq = Counter(sum(r[note+"_"+c] == "repeat" for c in CONDITIONS) for r in rows)
    if sum(freq.values()) != len(rows) or any(set(v)-set(OUTCOMES) for v in totals.values()):
        raise ValueError("Unknown outcome")
    return dict(totals=totals, repeat_frequency={str(n): freq[n] for n in range(6)})


def summarize(rows):
    strata = {}
    for n in range(4):
        group = [r for r in rows if sum(r["keep_"+c] == "repeat" for c in CONDITIONS[:3]) == n]
        strata[str(n)] = dict(sites=len(group), histories=len({r["history"] for r in group}),
                              outcomes={k: counts(group, k)["totals"] for k in NOTES})
    combos = {}
    for c in CONDITIONS:
        pairs = Counter((r["keep_"+c], r["withdraw_"+c]) for r in rows)
        combos[c] = {a: {b: pairs[a, b] for b in OUTCOMES} for a in OUTCOMES}
    return dict(sites=len(rows), histories=len({r["history"] for r in rows}), conditions=list(CONDITIONS),
                summaries={n: counts(rows, n) for n in NOTES}, keep_to_withdraw=combos,
                by_previous_keep_repeats=strata)


def check_inputs(root, version):
    manifest = load(root/"analysis"/"manifest.json")
    if manifest["study"] != version:
        raise ValueError("Unexpected release")
    for path, files in ((root, manifest["sources"]), (root/"analysis", manifest["outputs"])):
        for name, h in files.items():
            if digest((path/name).read_bytes()) != h:
                raise ValueError("Modified public data")


def derive(v14, v15, v16, output):
    check_inputs(v15, "release-v15-localization")
    check_inputs(v16, STUDY)
    plan = load(v16/"plan.json")
    earlier = load(v15/"plan.json")
    if (plan["inputs"] != earlier["inputs"]
            or digest((v14/"result.json").read_bytes()) != plan["inputs"]["result.json"]):
        raise ValueError("Changed parent archive")
    initial = {e["folder"]: e for e in load(v14/"result.json")["episodes"] if e["recovery"]["pair"]}
    specs = {s["folder"]: s for s in earlier["schedule"]}
    follow = {s["folder"]: (specs[s["folder"]], s["results"]) for s in load(v15/"result.json")["sites"]}
    if set(initial) != set(follow) or len(initial) != 60:
        raise ValueError("Parent sets differ")
    rows = load_rows(v16/"analysis"/"sites.csv")
    if table_summary(rows) != load(v16/"analysis"/"summary.json"):
        raise ValueError("Mismatched public results")
    matched = sorted(outcomes(plan, initial, follow, rows), key=lambda r: r["folder"])
    output.mkdir(parents=True, exist_ok=False)
    write_csv(output/"matched.csv", matched)
    save(output/"recurrence.json", summarize(matched))
    save(output/"manifest.json", dict(study=STUDY, inference="descriptive_only", model_calls=0,
         sources={p.parent.name+"/"+p.name: digest(p.read_bytes()) for p in
                  (v14/"result.json", v15/"result.json", v15/"plan.json", v16/"plan.json", v16/"analysis"/"sites.csv")},
         outputs={f.name: digest(f.read_bytes()) for f in sorted(output.iterdir())}))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("v14", "v15", "v16", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    derive(args.v14, args.v15, args.v16, args.output)
