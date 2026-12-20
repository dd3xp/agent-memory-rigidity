"""Compute paired endpoint, choice/execution differences and costs from public v16 data."""
from argparse import ArgumentParser
from collections import Counter
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import digest
from .analysis import usage_summary
from .repair_access_design import ACCESS, CALL_CAP, NOTES, SITES, SOURCE, STUDY, reconstruct
from .repair_access_public import reconstruct_rows
from .repair_access_score import summary
from .repair_access_trial import key
from .runner import load, save

ARMS = tuple(n+"_"+a for n in NOTES for a in ACCESS)
FIELDS = ("folder", "block", "current", "panel", "level", "position_group",
          "first_visibility", "keep_first", "withdraw_first", "history")
ORDERS = ("repeat", "switch", "none")
ENDPOINT = "correct_delivery"


def choice(row, prefix=""):
    if sum(row[prefix+k] for k in ORDERS) != 1:
        raise ValueError("Ambiguous order")
    return next(k for k in ORDERS if row[prefix+k])


def check_arm(row, mode):
    choice(row)
    choice(row, "declared_")
    if (row[ENDPOINT] != row["delivery"]*row["switch"]
            or row["moved"] > 1-row["none"]
            or not 0 <= row["binding"] <= row["blocked"] <= row["alternate_read"]
            or mode == "open" and row["blocked"]
            or row[mode+"_graph_correct_delivery"] != row[ENDPOINT]
            or row["local_graph_correct_delivery"] > row["open_graph_correct_delivery"]
            or row["actions"] > 15 or row["work"] < 0):
        raise ValueError("Inconsistent delivery, path or work")


def contrast(rows, left, right):
    pairs = [(r[left], r[right]) for r in rows]
    wins = sum(a[ENDPOINT] > b[ENDPOINT] for a, b in pairs)
    losses = sum(a[ENDPOINT] < b[ENDPOINT] for a, b in pairs)
    both = sum(a[ENDPOINT]*b[ENDPOINT] for a, b in pairs)
    return dict(n=len(rows), histories=len({r["history"] for r in rows}),
                left_only=wins, right_only=losses, both=both, neither=len(rows)-wins-losses-both,
                net=wins-losses, difference=(wins-losses)/len(rows),
                work_difference=sum(a["work"]-b["work"] for a, b in pairs))


def compare(rows):
    changes = {n: contrast(rows, n+"_local", n+"_open") for n in NOTES}
    changes["difference_of_differences"] = changes["keep"]["difference"]-changes["withdraw"]["difference"]
    return changes


def paired(rows, note):
    pairs = [(r[note+"_open"], r[note+"_local"]) for r in rows]
    cells = Counter((choice(a), choice(b)) for a, b in pairs)
    both = [(a, b) for a, b in pairs if a["delivery"] and b["delivery"]]
    return dict(open_to_local={a: {b: cells[a, b] for b in ORDERS} for a in ORDERS},
                delivered_both=len(both), both_open_work=sum(a["work"] for a, _ in both),
                both_local_work=sum(b["work"] for _, b in both),
                direct_rescues=sum(not a[ENDPOINT] and b["direct"] for a, b in pairs),
                direct_losses=sum(a["direct"] and not b[ENDPOINT] for a, b in pairs))


def table_summary(rows):
    for r in rows:
        for arm in ARMS:
            check_arm(r[arm], arm.split("_")[1])
    result = summary(rows)
    p = result["primary"]
    if p["p_two_sided"] >= 0.05:
        decision = "inconclusive"
    else:
        decision = "benefit" if p["difference"] > 0 else "harm"
    result.update(study=STUDY, model=SOURCE, registered_result=decision, local_minus_open=compare(rows),
                  paired={n: paired(rows, n) for n in NOTES},
                  keep_minus_withdraw={m: contrast(rows, "keep_"+m, "withdraw_"+m) for m in ACCESS})
    for field in ("panel", "block", "current", "history", "level", "first_visibility", "keep_first", "withdraw_first"):
        result["by_"+field] = {str(v): compare([r for r in rows if r[field] == v])
                               for v in sorted({r[field] for r in rows})}
    result["omit_block"] = {str(v): compare([r for r in rows if r["block"] != v])
                            for v in sorted({r["block"] for r in rows})}
    effects = Counter(sum(r["keep_local"][ENDPOINT]-r["keep_open"][ENDPOINT]
                          for r in rows if r["position_group"] == g) for g in range(1, SITES//2+1))
    result["group_effect_counts"] = {str(d): effects[d] for d in range(-2, 3)}
    if sum(d*count for d, count in effects.items()) != p["local_minus_open"]:
        raise ValueError("Randomization group totals differ")
    return result


def decisions(plan, restored, rows):
    for spec, site, r in zip(plan["schedule"], restored["sites"], rows, strict=True):
        r["history"] = spec["note_sha256"][:12]
        for pos, item in enumerate(spec["sequence"], 1):
            arm = key(item)
            branch = site["results"][arm]
            edge, metrics = branch["edge"], r[arm]
            events = edge["result"]["trace"]
            first = next((e for e in events if e["status"] == "materialized"), None)
            action = first["action"] if first else ("", "")
            if choice(metrics) != ("none" if first is None else "repeat"
                                   if action[1] == spec["rejected_order"] else "switch"):
                raise ValueError("First executed order differs")
            start = spec["workspace"]
            workspace = first["state"]["workspace"] if first else ""
            metrics.update(invalid=int(branch["submitted"] is None),
                           direct=int(metrics[ENDPOINT] and metrics["actions"] == 2 and metrics["work"] == 256),
                           reread=int(any(e["status"] == "read" for e in events)),
                           changed_method=int(bool(first) and action[0] != spec["method"]),
                           moved_repeat=metrics["moved"]*metrics["repeat"])
            yield {k: r[k] for k in FIELDS} | dict(
                slot=item["slot"], position=pos, note=item["note"], access=item["access"],
                initial_workspace=start, first_workspace=workspace, first_method=action[0],
                declared_order=choice(metrics, "declared_"), actual_order=choice(metrics),
                parent_work=edge["result"]["charged_work"]-metrics["work"], **metrics)


def write_csv(path, rows):
    with path.open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def load_rows(path):
    with path.open("r", encoding="utf8", newline="") as f:
        items = list(csv.DictReader(f))
    flat = []
    for r in items:
        row = {k: int(r[k]) if k in ("block", "level", "position_group") else r[k] for k in FIELDS}
        for a in ARMS:
            row[a] = {k[len(a)+1:]: int(v) for k, v in r.items() if k.startswith(a+"_")}
        flat.append(row)
    return flat


def paired_inputs(ledger, note):
    """Use only terminal input counts for each pair. Total charges include physical attempts."""
    groups = {}
    for call in ledger:
        if call["arm"].startswith(note+"_"):
            attempts = call["physical_attempts"]
            x = attempts[-1]["usage"].get("input_tokens") if attempts else None
            groups.setdefault(call["folder"], {})[call["arm"]] = x
    pairs = [(r[note+"_local"], r[note+"_open"]) for r in groups.values()]
    diffs = [a-b for a, b in pairs if type(a) is int and type(b) is int]
    return dict(pairs=len(pairs), unknown=len(pairs)-len(diffs),
                local_minus_open={str(k): v for k, v in sorted(Counter(diffs).items())})


def derive(parent, source, output):
    files = ("plan.json", "result.json", "model-decisions.json")
    plan, public, ledger = [load(source/name) for name in files]
    with TemporaryDirectory() as tmp:
        sites = reconstruct(parent, Path(tmp)/"worlds")
        rows, restored = reconstruct_rows(sites, plan, public, ledger)
    long = list(decisions(plan, restored, rows))
    if (len(long) != CALL_CAP or len(rows) != SITES
            or len({r["history"] for r in rows}) != len({s["note_sha256"] for s in plan["schedule"]})):
        raise ValueError("Incomplete schedule or colliding history identifiers")
    flat = [{k: r[k] for k in FIELDS} | {a+"_"+m: v for a in ARMS for m, v in r[a].items()}
            for r in rows]
    stats = table_summary(rows)
    usage = {a: usage_summary(c for c in ledger if c["arm"] == a)[SOURCE] for a in ARMS}
    usage["total"] = usage_summary(ledger)[SOURCE]
    usage["matched_input_tokens"] = {n: paired_inputs(ledger, n) for n in NOTES}
    output.mkdir(parents=True, exist_ok=False)
    write_csv(output/"sites.csv", flat)
    write_csv(output/"decisions.csv", long)
    if rows != load_rows(output/"sites.csv"):
        raise ValueError("Different paired outcomes after CSV export")
    save(output/"summary.json", stats)
    save(output/"usage.json", usage)
    save(output/"manifest.json", dict(study=STUDY, model=SOURCE, parent_commit=plan["parent_commit"],
        parent_inputs=plan["inputs"], sources={f: digest((source/f).read_bytes()) for f in files},
        outputs={f.name: digest(f.read_bytes()) for f in sorted(output.iterdir())}))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("parent_release", type=Path)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    derive(args.parent_release, args.release, args.output)
