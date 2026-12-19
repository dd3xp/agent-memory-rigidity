"""Post hoc checks on the v8 public data. No model calls or trajectory resampling."""
import csv
import json
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARMS = ("facts", "procedure")
READERS = ("origin", "transfer")
WORLDS = ("stable", "changed")
PROBES = ("natural", "placebo", "diagnostic")


def load_json(name):
    return json.loads((HERE / name).read_bytes())


def anchor_counts(histories, learning):
    counts = {}
    for history in histories:
        h = history["cohort"]
        anchors = [task["anchor"] for task in learning if task["cohort"] == h]
        tasks = history["old_tasks"]
        if len(anchors) != 2 or len(set(anchors)) != 1 or len(tasks) != 2 or h in counts:
            raise ValueError("Expected one stable anchor over exactly two prior releases")
        counts[h] = sum(t["exact"] and t["final_slot"] == anchors[0] for t in tasks)
    return counts


def first_processing_turn(episode):
    trace = episode["result"]["trace"]
    states = episode["states"]
    stops = [s["trace_position"] for s in states[1:]] + [len(trace)]
    for s, stop in zip(states, stops, strict=True):
        batch = trace[s["trace_position"]:stop]
        if any(t["status"] == "materialized" for t in batch):
            return str(s["turn"])
    return "none"


def swap_pairs(rows, reader, cohorts):
    selected = {}
    for r in rows:
        if r["reader_kind"] != reader or r["probe"] != "natural" or r["panel"] != "swap":
            continue
        key = (int(r["cohort"]), r["world"], int(r["level"]), r["arm"])
        if key in selected:
            raise ValueError("Duplicate assignment")
        selected[key] = r
    if set(selected) != set(product(cohorts, WORLDS, (1, 2, 3), ARMS)):
        raise ValueError("Missing or extra swap assignment")
    return [(h, selected[h, w, n, "facts"], selected[h, w, n, "procedure"])
            for h, w, n in product(cohorts, WORLDS, (1, 2, 3))]


def describe(pairs):
    delta = defaultdict(int)
    for h, f, p in pairs:
        delta[h] += int(p["costly_anchor"] == "True") - int(f["costly_anchor"] == "True")
    result = {"pairs": len(pairs), "net_events_by_history": dict(delta)}
    for j, arm in enumerate(ARMS, 1):
        rows = [row[j] for row in pairs]
        result[arm] = {
            "costly_anchor": sum(row["costly_anchor"] == "True" for row in rows),
            "delivered": sum(row["exact"] == "True" for row in rows),
            "all_work_including_failures": sum(int(row["charged_work"]) for row in rows),
        }
    return result


def by_reader(rows, counts, reader):
    pairs = swap_pairs(rows, reader, counts)
    out = {"all": describe(pairs)}
    for n in sorted(set(counts.values())):
        out[f"prior_deliveries_via_anchor_{n}"] = describe([p for p in pairs if counts[p[0]] == n])
    mutual = [(h, f, p) for h, f, p in pairs if f["informed_read"] == p["informed_read"] == "True"]
    out["jointly_informed"] = describe(mutual)
    out["jointly_informed"]["first_loss_changes"] = dict(Counter(
        str(int(p["informed_loss"]) - int(f["informed_loss"])) for _, f, p in mutual))
    out["jointly_informed_and_delivered"] = describe([
        (h, f, p) for h, f, p in mutual if f["exact"] == p["exact"] == "True"])
    return out


def timing(episodes):
    out = {}
    for world, probe in product(WORLDS, PROBES):
        group = [e for e in episodes if e["world"] == world and e["probe"] == probe
                 and e["level"] == 1 and e["reader_kind"] == "origin"]
        cells = {(e["cohort"], e["panel"], e["arm"]) for e in group}
        if len(group) != 32 or cells != set(product(range(1, 9), ("fixed", "swap"), ARMS)):
            raise ValueError("Unexpected question block")
        out[f"{world}/{probe}"] = dict(Counter(map(first_processing_turn, group)))
    return out


def summarize():
    verified = load_json("verification.json")
    if verified["status"] != "passed":
        raise ValueError("Run not verified")
    for name in ("result.json", "graphs.json", "analysis/episodes.csv"):
        expected = verified["public_projection_and_analysis"][name]
        if sha256((HERE / name).read_bytes()).hexdigest() != expected["sha256"]:
            raise ValueError(f"Source changed: {name}")
    data = load_json("result.json")
    counts = anchor_counts(data["histories"], load_json("graphs.json")["learning"])
    with (HERE / "analysis/episodes.csv").open(encoding="utf-8", newline="") as table:
        rows = list(csv.DictReader(table))
    return {
        "scope": "Exploratory only. History, location, note and held-out dataset co-vary.",
        "old_anchor_deliveries": counts,
        "natural_swap": {reader: by_reader(rows, counts, reader) for reader in READERS},
        "origin_level_1_first_actual_processing_turn": timing(data["episodes"]),
    }


if __name__ == "__main__":
    print(json.dumps(summarize(), indent=2, sort_keys=True))
