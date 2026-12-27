"""Recalculate the one-admission descriptive table using public counts alone."""
import json
from pathlib import Path


ARMS = ("procedure", "facts")


def require(ok):
    if not ok:
        raise ValueError("Inconsistent grouped measurements")


def counts(row):
    n = row["n"]
    require(n == 4 and [x["cap"] for x in row["caps"]] == list(range(62, 75, 2)))
    for layer in row["caps"]:
        values = [layer[k] for k in ("both", "neither", "facts_only", "procedure_only")]
        require(min(values) >= 0 and sum(values) == n)
    for a, b in zip(row["caps"], row["caps"][1:]):
        require(a["both"] <= b["both"] and a["neither"] >= b["neither"])
    for arm in ARMS:
        v = row[arm]
        require(all(type(x) is int and x >= 0 for x in v.values()))
        require(v["exact"] + v["absent"] + v["not_three"] + v["triple_wrong_amount"] == n)
        require(v["exact"] == v["volume_never_valid"] + v["wider_only"] + v["delivered"])
        require(v["delivered"] == v["delivered_core"] + v["delivered_added"])
        require(bool(n - v["absent"] - v["delivered"]) == bool(v["failure_work"]))
        require(v["old_vs_failure"] <= min(v["old"], v["delivered"] - row["joint"]))
        cumulative = [x["both"] + x[arm + "_only"] for x in row["caps"]]
        freq = [cumulative[0]] + [b-a for a, b in zip(cumulative, cumulative[1:])]
        require(min(freq) >= 0 and sum(freq) == v["delivered"])
        require(freq[0] == v["optimal"] and freq[-1 if row["changed"] else 0] == v["old"])
        require(sum(freq[2:5]) == v["delivered_added"])
        require(sum(f * (62 + 2*i) for i, f in enumerate(freq)) == v["delivered_work"])
    require(row["caps"][-1]["both"] == row["joint"])
    for span, key in (("joint", "paid_gap"), ("common", "common_gap")):
        require((row[key] is None) == (row[span] == 0))
        require(abs(row[key] or 0) <= 12*row[span])
    require(abs((row["paid_gap"] or 0)-(row["common_gap"] or 0)) <= 12*(row["joint"]-row["common"]))
    if row["changed"]:
        old = [row[a]["old"]-row[a]["old_vs_failure"] for a in ARMS]
        both = old[0] - row["costly_old"]
        require(old[1] - row["reverse_costly_old"] == both and 0 <= both <= min(old))
        require(sum(old) - both <= row["joint"])
    else:
        require(row["costly_old"] == row["reverse_costly_old"] == 0)


def split(r, q):
    require(q["aid"] == r["aid"] and q["compared"] == r["joint"])
    groups = q["costs"]
    require(sum(v["n"] for v in groups.values()) == r["joint"])
    require(sum(v["paid_gap"] or 0 for v in groups.values()) == (r["paid_gap"] or 0))
    common = q["both_old_stable_and_compared"]
    require(sum(v["same_origin"] for v in groups.values()) == common)
    require(0 <= q["both_old_stable"] - common <= 4-r["joint"])
    for key, direction in (("costly_old", 1), ("reverse_costly_old", -1), ("same_old_status", 0)):
        item = groups[key]
        n, paid = item["n"], item["paid_gap"]
        require(0 <= item["same_origin"] <= n and (paid is None) == (n == 0))
        require(abs(paid or 0) <= 12*n)
        if direction:
            require(n == r[key] and direction*(paid or 0) >= 2*n)


def reconcile(data):
    entry = data["enrollment"]
    require(entry["eligible"] == 1 and entry["no_success"] == 2 and entry["valid_notes"] == 3)
    require(entry["practice_deliveries"] in (1, 2))
    rows = data["by_price_and_hint"]
    table = {(x["changed"], x["aid"]): x for x in rows}
    require(len(rows) == len(table) == 4)
    for row in rows:
        counts(row)
    gain = loss = delta = 0
    for c in (False, True):
        base, aided = table[c, False], table[c, True]
        delta += sum(aided[k]["exact"] - base[k]["exact"] for k in ARMS)
        flow = data["joint_changes_by_price"][int(c)]
        m = flow["matrix"]
        require(flow["changed"] == c and len(m) == 3 and all(len(v) == 3 and min(v) >= 0 for v in m))
        require(sum(map(sum, m)) == 4)
        require(sum(m[2]) == base["joint"] and sum(v[2] for v in m) == aided["joint"])
        require(m[2][2] == base["common"] == aided["common"] == flow["common"])
        require(flow["net_amount_boundary"] == m[0][2] - m[2][0])
        require(flow["net_volume_boundary"] == m[1][2] - m[2][1])
        require(flow["gained"] == m[0][2] + m[1][2] and flow["lost"] == m[2][0] + m[2][1])
        require(flow["neither"] == 4 - flow["common"] - flow["lost"] - flow["gained"])
        gain += flow["gained"]
        loss += flow["lost"]
        split(table[True, c], data["changed_price_components"][int(c)])
        signs = data["slope_directions"][int(c)]
        require(signs["changed"] == c and signs["negative"]+signs["positive"]+signs["tied"] == 2)
    main = data["primary"]
    require(main["estimate"] and main["pairs"] == 16 and main["admissions"] == 1)
    require(main["joint"] == dict(positive=gain, negative=loss, tied=8-gain-loss))
    require(main["histories"] == dict(positive=int(gain > loss), negative=int(gain < loss), tied=int(gain == loss)))
    require(main["net_joint"] == gain-loss and main["net_exact"] == delta)
    require(main["aided_changed_joint"] == table[True, True]["joint"] and main["aided_changed_total"] == 4)
    gate = (main["admissions"] >= 2 and main["histories"]["positive"] >= 2 and gain > loss
            and delta > 0 and 2*main["aided_changed_joint"] >= main["aided_changed_total"])
    require(main["gate"] is gate)
    return dict(gained=gain, lost=loss, net_exact=delta, gate=gate,
                added=sum(r[k]["delivered_added"] for r in rows for k in ARMS))


if __name__ == "__main__":
    path = Path(__file__).resolve().with_name("aggregates.json")
    print(json.dumps(reconcile(json.loads(path.read_bytes())), sort_keys=True))
