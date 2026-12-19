"""Post hoc behavior immediately after voluntary inspection in v8 and v9."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .rejection_paths import CURRENT, OLD, V8, V9
from .runner import load, save


def inspected(e):
    states = e["states"]
    return (len(states) >= 2 and states[1]["trace_position"] == 1
            and states[1]["catalog_known"] and e["result"]["trace"][0]["status"] == "catalog_inspected")


def second(e):
    states, trace = e["states"], e["result"]["trace"]
    if not inspected(e):
        raise ValueError("Unobserved catalog")
    stop = states[2]["trace_position"] if len(states) > 2 else len(trace)
    batch = trace[1:stop]
    op = next((r for r in batch if r["status"] == "materialized"), None)
    order = op["action"][1] if op else "none"
    return {"slot": e["first_slot"] + 1, "order": order, "deferred": not op, "exact": e["result"]["exact"],
            "wrong": bool(op and order == (OLD if e["world"] == "changed" else CURRENT)),
            "delivered_now": any(r["status"] == "published" for r in batch)}


def measure(source):
    check = load(source/"verification.json")
    path = source/"result.json"
    if check["status"] != "passed" or digest(path.read_bytes()) != check["public_projection_and_analysis"]["result.json"]["sha256"]:
        raise ValueError("Expected verified trajectory report")
    report = load(path)
    if report["study"] not in (V8, V9):
        raise ValueError("Expected discovery or repetition data")
    pairs = {}
    for e in report["episodes"]:
        if e["probe"] != "natural":
            continue
        key = e["cohort"], e["reader_kind"], e["world"], e["panel"], e["level"]
        pair = pairs.setdefault(key, {})
        if e["arm"] in pair:
            raise ValueError("Repeated assignment")
        pair[e["arm"]] = e
    if len(pairs) != 224:
        raise ValueError("Incomplete matching frame")
    rows = []
    for (h, reader, world, panel, n), pair in sorted(pairs.items()):
        a, b = pair["facts"], pair["procedure"]
        if any(a[k] != b[k] for k in ("historical_facts_sha256", "reader_model", "catalog_sha256", "layout")):
            raise ValueError("Inconsistent pairing")
        both = inspected(a) and inspected(b)
        matched = (both and a["result"]["trace"][0] == b["result"]["trace"][0]
                   and a["states"][0].get("tool_feedback") == b["states"][0].get("tool_feedback"))
        row = {"history": h, "reader": reader, "world": world, "panel": panel, "level": n,
               "both_inspected": both, "matched": matched}
        if matched:
            row.update(facts=second(a), procedure=second(b))
        rows.append(row)
    return rows


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    save(args.output, measure(args.source))
