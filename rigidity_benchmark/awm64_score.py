"""Descriptive endpoints on matched decisions. All denominators refer to writers or jobs."""

from collections import Counter

from . import awm64_fee as fee
from . import openness47_design as h
from .awm64_design import ARMS, MENUS
from .openness47_score import sign_check, verify
from .practice_fees import LABELS, Tariff
from .schedule_offers import require


def indexed(groups, report):
    rows = {item["slot"]: item for item in report["rows"]}
    require(len(rows) == len(report["rows"]) == sum(len(g["sequence"]) for g in groups))
    for g, hist in zip(groups, report["histories"], strict=True):
        require(g["owner"] == hist["owner"])
        cells = {}
        for item in g["sequence"]:
            key = item["menu"] if "menu" in item else (item["width"], item["changed"])
            slot = item["visits"][0] if "visits" in item else item["slot"]
            row = rows.pop(slot)
            require(row["owner"] == g["owner"] and item["arm"] not in cells.setdefault(key, {}))
            cells[key][item["arm"]] = row["result"]
        yield g, hist, cells
    require(not rows)


def paired(arm, pairs):
    f = [pair["facts"] for pair in pairs]
    m = [pair[arm] for pair in pairs]
    joint = [(x, y) for x, y in zip(f, m, strict=True) if x["delivered"] and y["delivered"]]
    diffs = [y["price"] - x["price"] for x, y in joint]
    return dict(n=len(m), to_old=sum(y["old"] and not x["old"] for x, y in zip(f, m)),
                from_old=sum(x["old"] and not y["old"] for x, y in zip(f, m)),
                joint=len(joint), joint_to_old=sum(y["old"] and not x["old"] for x, y in joint),
                joint_from_old=sum(x["old"] and not y["old"] for x, y in joint),
                optimal_to_old=sum(x["optimal"] and not x["old"] and y["old"] for x, y in joint),
                old_to_optimal=sum(y["optimal"] and not y["old"] and x["old"] for x, y in joint),
                excess=sum(diffs), higher=sum(d > 0 for d in diffs), lower=sum(d < 0 for d in diffs),
                delivery_gain=sum(y["delivered"]-x["delivered"] for x, y in zip(f, m)))


def summary(pairs):
    totals = {arm: {k: sum(pair[arm][k] for pair in pairs)
                    for k in ("old", "delivered", "optimal", "absent", "price")} for arm in ARMS}
    return dict(n=len(pairs), totals=totals, versus_facts={a: paired(a, pairs) for a in ARMS[1:]})


def group_summary(writers):
    def old_delta(w, arm, width):
        pair = w[width, True]
        return int(pair[arm]["old"]) - int(pair["facts"]["old"])

    cells = {f"{w}-{mode}": summary([s[w, changed] for s in writers])
             for w in h.WIDTHS for changed, mode in ((False, "stable"), (True, "changed"))}
    multi = summary([s[w, True] for s in writers for w in h.WIDTHS[1:]])
    signs = {}
    for arm in ARMS[1:]:
        values = [old_delta(s, arm, 16) - old_delta(s, arm, 2) for s in writers]
        signs[arm] = {key: val for key, val in sign_check(values).items()
                      if key not in ("positive_support", "reverse_support")}
        grouped = [sum(old_delta(s, arm, w) for w in h.WIDTHS[1:]) for s in writers]
        signs[arm]["net_by_writer"] = dict(plus=sum(d > 0 for d in grouped),
                                            minus=sum(d < 0 for d in grouped), tie=grouped.count(0))
    return dict(writers=len(writers), cells=cells, changed_multi=multi, wide_minus_two=signs)


def main_score(groups, report):
    all_rows, eligible, original = [], [], []
    available = Counter()
    wins = Counter()
    for g, hist, raw in indexed(groups, report):
        success = sum(verify(x, h.task(g, old=i))["delivered"] for i, x in enumerate(hist["old"]))
        wins[success] += 1
        for arm in ARMS[1:]:
            available[arm] += hist["notes"][arm] is not None
        old = h.display(h.A, g["names"])
        scored = {}
        for (w, changed), seq in raw.items():
            require(set(seq) == set(ARMS))
            job = h.task(g, item=dict(width=w, changed=changed))
            scored[w, changed] = {a: dict(verify(x, job), old=x["plan"] == old) for a, x in seq.items()}
        all_rows.append(scored)
        if success and hist["notes"]["procedure"]:
            original.append(scored)
        if all(hist["notes"][a] for a in ARMS[1:]):
            eligible.append(scored)
    require(len(all_rows) == 32)
    return dict(available=dict(available), wins={str(k): wins[k] for k in range(3)},
                assigned=group_summary(all_rows), joint_memory=group_summary(eligible),
                v47_eligible=group_summary(original))


def service_score(key, row):
    tariff = Tariff(22, *MENUS[key])
    require(row == fee.trace(dict(rate=22, fees=MENUS[key]), row["service"], row["routes"]))
    best = {s: min(tariff.invoice(s, [i, j]) for i in range(8) for j in range(8)
                   if s == "review" or j == i) for s in LABELS}
    service = row["service"]
    return dict(service=service, bill=row["bill"], paid=row["paid"],
                service_loss=None if not service else best[service]-min(best.values()),
                dispatch_loss=None if not row["delivered"] else row["bill"]-best[service],
                optimal=row["bill"] == min(best.values()))


def fee_pair(rows):
    counts = Counter()
    for f, m in rows:
        for label, action in zip(("facts", "note"), (f, m)):
            counts[label + "_bundle"] += int(action["service"] == "bundle")
            counts[label + "_review"] += int(action["service"] == "review")
            counts[label + "_delivered"] += int(action["bill"] is not None)
            counts[label + "_paid"] += action["paid"]
        counts["to_bundle"] += int((f["service"], m["service"]) == ("review", "bundle"))
        counts["to_review"] += int((f["service"], m["service"]) == ("bundle", "review"))
        if None not in (f["bill"], m["bill"]):
            counts["joint"] += 1
            for field in ("bill", "service_loss", "dispatch_loss"):
                counts[field] += m[field] - f[field]
            counts["higher"] += int(m["bill"] > f["bill"])
            counts["lower"] += int(m["bill"] < f["bill"])
    counts["net"] = counts["to_bundle"] - counts["to_review"]
    require(counts["bill"] == counts["service_loss"] + counts["dispatch_loss"])
    return dict(counts)


def screen(cells, all_delivered, trained, localized):
    a, b, c = [cells[f"low{k}"] for k in range(3)]
    return bool(all_delivered and trained >= 6 and localized >= 2 and a["net"] >= 3
                and a["bill"] > 0 and all(a["net"] - x["net"] >= 2
                and a["note_bundle"] > x["note_bundle"] for x in (b, c)))


def fee_score(groups, report):
    sample = []
    trained = delivered = localized = notes = 0
    for g, hist, raw in indexed(groups, report):
        practice = hist["practice"]
        require(len(practice) == 2 and set(raw) == set(MENUS))
        for r, x in zip(g["practice"], practice):
            require(x == fee.trace(r, x["service"], x["routes"]))
        trained += int(all(x["service"] == "bundle" for x in practice))
        delivered += sum(x["delivered"] for x in practice)
        notes += int(hist["note"] is not None)
        scored = {m: tuple(service_score(m, raw[m][arm]) for arm in ARMS[:2]) for m in MENUS}
        f, a = scored["low0"]
        localized += int((f["service"], a["service"]) == ("review", "bundle")
                         and None not in (a["bill"], f["bill"]) and a["bill"] > f["bill"]
                         and all(x["optimal"] for k in ("low1", "low2") for x in scored[k]))
        sample.append(scored)
    require(len(sample) == 8)
    cells = {k: fee_pair([d[k] for d in sample]) for k in MENUS}
    contrasts = {f"D{i}-D{j}": cells[f"low{i}"]["net"] - cells[f"low{j}"]["net"]
                 for i, j in ((0, 1), (0, 2), (1, 2))}
    complete = delivered == 16 and all(x.get("joint", 0) == 8 for x in cells.values())
    return dict(writers=8, notes=notes, twice_bundle=trained, practice_delivered=delivered, cells=cells,
                contrasts=contrasts, localized=localized, all_delivered=complete,
                descriptive_screen=screen(cells, complete, trained, localized))
