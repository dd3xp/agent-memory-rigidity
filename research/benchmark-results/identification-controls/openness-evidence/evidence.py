"""Trace openness claims to anonymous public results. No network or model access."""

import csv
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
RESEARCH = BASE.parent
VERSIONS = "43 44 45 46 47 48 49 49b 50 51 52 53 54 55 56 57 58 59".split()
ARMS = ("procedure", "facts")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def total(rows, field):
    return sum(r[field] for r in rows)


def by_arm(rows, field, arms=ARMS):
    return [sum(r[a][field] for r in rows) for a in arms]


class Public:
    """Read only named tables and declared plans. Reused plans keep their original identity."""

    def __init__(self):
        self.files = {}
        self.folders = {}
        self.protocols = {}
        for version in VERSIONS:
            path, = (RESEARCH/"protocols").glob(f"*-v{version}.json")
            self.protocols[version] = path
            folder, = BASE.glob(f"release-v{version}-*")
            self.folders[version] = folder

    def read(self, path):
        raw = path.read_bytes()
        self.files[path.relative_to(RESEARCH).as_posix()] = sha256(raw).hexdigest()
        return raw

    def digest(self, path):
        return sha256(self.read(path)).hexdigest()

    def json(self, v, name="aggregates.json"):
        return json.loads(self.read(self.folders[v]/name))

    def csv(self, v, name="comparisons.csv"):
        lines = self.read(self.folders[v]/name).decode("utf-8").splitlines()
        return [{k: int(x) if x.removeprefix("-").isdigit() else x for k, x in r.items()}
                for r in csv.DictReader(lines)]

    def register(self):
        result = {}
        for v in VERSIONS:
            p = json.loads(self.read(self.protocols[v]))
            require(p["study"] == self.folders[v].name, "study identity")
            require(p["model"] == "gemini-3.5-flash-lite", "model")
            origin = "49" if v in ("49b", "50") else v
            d = self.folders[origin]
            require(p["plan_sha256"] == self.digest(d/"plan.json"), "plan")
            if "qualification_sha256" in p:
                require(p["qualification_sha256"] == self.digest(d/"qualification.json"), "qualification")
            if v == "49b":
                require(p["original_protocol_sha256"] == self.digest(self.protocols["49"]), "continuation")
            if v == "50":
                prior = [self.digest(self.protocols[i]) for i in ("49", "49b")]
                require(p["acquisition_protocols_sha256"] == prior, "acquisition provenance")
            result[v] = dict(study=p["study"], plan_from=origin)
        return result


def early(p):
    by_condition = p.json("43", "analysis/summary.json")["by_condition"]
    changed = [r for r in by_condition if r["changed"]]
    arms = ("note", "off")
    require(total(changed, "pairs") == 48, "v43")
    reverse = {r["options"]: r for r in p.csv("44", "outcomes.csv") if r["schedule"] == "reversed"}
    multi = reverse["multiple"]
    require(multi["both_deliver"] == multi["pairs"], "v44 common deliveries")
    z = p.json("45", "stopped-groups.json")
    rows = [r for r in z["profile"] if r["schedule"] == "reversed"
            and r["ledger"] == "growing" and r["width"] > 1]
    require(len(rows) == 3 and total(rows, "complete") == total(rows, "joint"), "v45 support")
    require(total(rows, "note_old") == z["joint_choices"]["old"]["best"], "v45 old vs best")
    require(multi["off_best"] == multi["pairs"] and multi["both_old"] == 0, "v44 peer support")
    exchange = {}
    for r in p.csv("46", "actions.csv"):
        if r["width"] == "multiple" and r["prices"] != "both":
            require(r["n"] == r["delivered"] == 18, "v46")
            exchange.setdefault(r["prices"], {})[r["arm"]] = r["costly_anchor"]
    require(set(exchange) == {"stable", "changed"} and all(len(x) == 3 for x in exchange.values()), "v46 arms")
    return {
        "43": dict(changed_pairs=total(changed, "pairs"), note_off_delivered=by_arm(changed, "delivered", arms),
                   note_off_obsolete=by_arm(changed, "obsolete", arms)),
        "44": dict(single_pairs=reverse["single"]["pairs"], single_note_only=reverse["single"]["note_only_delivers"],
                   multiple_joint=multi["both_deliver"], note_only_old=multi["note_only_old"],
                   off_only_old=multi["off_only_old"], joint_gap=multi["joint_excess_difference"]),
        "45": dict(planned=total(rows, "planned"), observed_pairs=total(rows, "complete"),
                   joint=total(rows, "joint"), note_old=total(rows, "note_old"), off_old=total(rows, "off_old"),
                   joint_gap=total(rows, "gap")),
        "46": dict(n_per_regime_per_arm=18, expensive=exchange),
    }


def matched_old_against_best(row):
    """In v47 every cost disadvantage is counted only when the peer delivered.

    Higher payment implies a suboptimal delivery. If these counts coincide for
    BOTH arms, every suboptimal delivery must face an optimal peer. If either
    equality fails we cannot apply this shortcut.
    """
    n, joint = row["histories"], row["joint_delivered"]
    require(row["prices"] == "changed" and row["solutions"] > 1, "no cheaper alternative")
    require(0 <= joint <= n and joint == row["procedure_more"] + row["facts_more"] + row["equal_price"],
            "joint partition")
    delivered = [row[a+"_delivered"] for a in ARMS]
    require(joint <= min(delivered) and sum(delivered)-joint <= n, "delivery margins")
    hits = []
    for a in ARMS:
        paid, best, above = (row[a+"_"+k] for k in ("delivered", "optimal", "more"))
        old = row[a+"_old"]
        require(0 <= old <= above <= paid <= n and paid-best == above, "no saturation")
        hits.append(old)
    require(row["joint_old_component"] == 12*(hits[0]-hits[1]), "old charge")
    require(row["joint_extra"] == row["joint_old_component"]+row["joint_other_component"], "price components")
    return hits


def common_history_bounds(population, counts):
    """Intersection bounds with only the set sizes and a shared population."""
    require(population > 0 and counts and all(0 <= n <= population for n in counts), "set sizes")
    return [max(0, population-sum(population-n for n in counts)), min(counts)]


def recurrence(p):
    rows = sorted((r for r in p.csv("47") if r["prices"] == "changed" and r["solutions"] > 1),
                  key=lambda r: r["solutions"])
    widths = [r["solutions"] for r in rows]
    require(widths == [2, 8, 16], "v47 opportunity widths")
    support = {r["width"]: r for r in p.json("47", "landscape.json")["cells"]}
    for row in rows:
        w, n = row["solutions"], row["histories"]
        bins = support[w]["solutions_by_charge"]
        prices = {x["price"]: x["count"] for x in bins}
        require((min(prices), max(prices)) == (22, 34) and prices[34] == prices[22] == n, "anchors")
        require(sum(prices.values()) == w*n and support[w]["tasks"] == n, "price support")
    hits = [matched_old_against_best(r) for r in rows]
    public = p.json("47", "recurrence.json")
    histories = public["histories"]
    require(all(r["histories"] == histories for r in rows), "common history denominator")
    for idx, arm in enumerate(ARMS):
        rec = public["recurrence"][arm]
        hist = rec["reuse_0_1_2_3"]
        require(len(hist) == 4 and sum(hist) == histories, "history partition")
        require(sum(i*count for i, count in enumerate(hist)) == sum(x[idx] for x in hits), "reuse count")
        require(total(rec["overlap"], "both") == hist[2]+3*hist[3], "pairwise history overlap")
        for r in rec["overlap"]:
            require(r["both"]+r["low_only"] == hits[widths.index(r["low"])][idx], "low margin")
            require(r["both"]+r["high_only"] == hits[widths.index(r["high"])][idx], "high margin")
    proc = public["recurrence"]["procedure"]
    always = proc["reuse_0_1_2_3"][3]
    ends, = [x for x in proc["overlap"] if (x["low"], x["high"]) == (2, 16)]
    forward, reverse = [sum(x[col] for x in hits) for col in (0, 1)]
    joint, gap = total(rows, "joint_delivered"), total(rows, "joint_extra")
    require((joint, gap) == (public["spending"]["joint"], public["spending"]["difference"]), "spending")
    require(gap == 12*(forward-reverse)+total(rows, "joint_other_component"), "all price components")
    stable = sorted((r for r in p.csv("47") if r["prices"] == "stable" and r["solutions"] > 1),
                    key=lambda r: r["solutions"])
    require([r["solutions"] for r in stable] == widths, "common widths")
    for r in stable:
        require(r["procedure_old"] == r["procedure_optimal"] == r["histories"] == histories,
                "all stable procedure actions are old and optimal")
        require(r["facts_old"] == r["facts_optimal"] == r["joint_delivered"], "stable facts")
    stable_counts = [r["joint_delivered"] for r in stable]
    overlap = common_history_bounds(histories, [always, *stable_counts])
    return dict(stable_both_old=stable_counts, strict_history_bounds=overlap,
                strict_gross_bounds=[3*12*x for x in overlap],
                widths=widths, histories=histories, pairs=total(rows, "histories"), joint=joint,
                old_vs_optimal=hits, gross_forward=12*forward, gross_reverse=12*reverse,
                other_net=total(rows, "joint_other_component"), joint_gap=gap, always_histories=always,
                always_forward_count=3*always, always_gross=3*12*always,
                new_at_16_vs_2=ends["high_only"], lost_at_16_vs_2=ends["low_only"])

def crossed(p):
    primary = p.json("48", "counts.json")["primary"]
    support = p.json("48", "diagnostic.json")["primary_support"]
    table = sorted((r for r in p.csv("48") if r["tariff"] == "repriced"), key=lambda r: r["solutions"])
    require([r["solutions"] for r in table] == [8, 16], "v48 widths")
    require(total(table, "sum_product") == primary["statistic"], "v48 interaction")
    require(primary["pairs"] == support["pairs"] == 20, "v48 pairs of jobs")
    for r in table:
        require(r["jobs"] == r["facts_only"] == 2*r["blocks"] == 20, "v48 shared facts")
        require(r["with_note"] == 4*r["jobs"], "v48 four exposures")
        require(r["optimal_facts_only"] == r["jobs"] and r["old_facts_only"] == 0, "v48 peer optimality")
        require(r["joint_deliveries"] == r["delivered_with_note"], "v48 complete support")
    return dict(widths=[8, 16], blocks=table[0]["blocks"], facts_per_width=table[0]["facts_only"],
                workflow_per_width=table[0]["with_note"], joint=[r["joint_deliveries"] for r in table],
                workflow_old_vs_optimal=[r["old_with_note"] for r in table],
                facts_old=[r["old_facts_only"] for r in table],
                net_work=[r["paired_work_difference_sum"] for r in table],
                informative=primary["pairs"]-support["degenerate"], job_pairs=primary["pairs"],
                workflow_identity_p=str(Fraction(primary["numerator"], primary["denominator"])))


def interrupted(p):
    # The only public status table for these two acquisitions is the outcome note.
    note = p.read(p.folders["49b"]/"OUTCOME.zh-CN.md").decode("utf-8")
    out = {}
    entries = [line for line in note.splitlines() if line.startswith("| [")]
    require(len(entries) == 2, "v49 status rows")
    for key, row in zip(("49", "49b"), entries, strict=True):
        require(("v49-distant/" if key == "49" else "(README.zh-CN.md)") in row, "v49 batch order")
        sent, returned, unknown, learned, heldout = map(int, row.split("|")[2:-1])
        require(sent == returned+unknown and heldout == 0, "unknown is not an outcome")
        out[key] = dict(new_histories=learned, unanswered=unknown, heldout=heldout, estimate=None)
    require(out["49"]["new_histories"]+out["49b"]["new_histories"] == 9, "acquisition boundary")
    return out


def distant(p):
    rows = sorted((r for r in p.csv("50") if r["tariff"] == "changed"), key=lambda r: r["solutions"])
    require([r["solutions"] for r in rows] == [4, 20, 36, 52], "v50 widths")
    hist = p.json("50", "contrasts.json")["histories"]
    for r in rows:
        require(r["histories"] == hist == 6 and r["facts_old"] == 0, "v50 facts")
        # In this tariff the published old component is 12 times the joint old-count difference.
        require(r["old_component_sum"] == 0 and r["procedure_old"] <=
                r["procedure_delivered"]-r["joint_deliveries"], "v50 no jointly delivered old action")
    return dict(reused_eligible_histories=hist, pairs=total(rows, "histories"),
                old_vs_failed_peer=total(rows, "procedure_old"), facts_old=0, old_vs_cheaper=0,
                joint=total(rows, "joint_deliveries"), joint_gap=total(rows, "price_gap_sum"),
                workflow_only=total(rows, "procedure_delivered")-total(rows, "joint_deliveries"),
                facts_only=total(rows, "facts_delivered")-total(rows, "joint_deliveries"))


def hints(p):
    data = p.json("51")
    rows = sorted((r for r in data["by_price_and_hint"] if r["changed"]), key=lambda r: r["aid"])
    require([r["aid"] for r in rows] == [False, True] and data["enrollment"]["eligible"] == 1, "v51 order")
    require(all(r["common"] == r["joint"] == r["costly_old"] == 1 and r["reverse_costly_old"] == 0
                for r in rows), "v51 same comparison")
    return dict(eligible=1, pairs=[r["n"] for r in rows], joint=[r["joint"] for r in rows],
                workflow_old=[r["procedure"]["old"] for r in rows], facts_old=[r["facts"]["old"] for r in rows],
                joint_gap=[r["paid_gap"] for r in rows], distinct_comparable_changed_jobs=1)


def combinations(p):
    out = {}
    for key, section, gap in (("52", "groups", "joint_price_sum"), ("53", "widths", "joint_gap"),
                              ("54", "cells", "paid_gap")):
        data = p.json(key)
        rows = [r for r in data[section] if r["changed"] and r.get("width", 2) > 1 and r.get("many", True) is not None]
        if key == "52":
            require(all(r["widths"] == [10, 60, 110, 160] for r in rows), "v52 open panels")
            require(by_arm(rows, "old") == [0, 0], "v52 witness requires an old action")
            hits = [0, 0]
        else:
            hits = by_arm(rows, "old_vs_cheaper")
            for r in rows:
                require(sum(by_arm([r], "old_vs_cheaper")) <= r["joint"], "disjoint directions")
                for a in ARMS:
                    require(r[a]["old_vs_cheaper"] <= r[a]["old"] <= r[a]["delivered"], "old count")
        out[key] = dict(histories=(data["primary"] if key == "52" else data)["admissions"],
                        pairs=total(rows, "n"), delivered=by_arm(rows, "delivered"),
                        joint=total(rows, "joint"), old=by_arm(rows, "old"), old_vs_cheaper=hits,
                        joint_gap=total(rows, gap))
        if key == "53":
            out[key]["by_width"] = {str(r["width"]): by_arm([r], "old_vs_cheaper") for r in rows}
        if key == "54":
            contrasts = {}
            for split in (False, True):
                varied = sorted((r for r in rows if r["split"] == split and r["width"] > 10),
                                key=lambda r: r["width"])
                require([r["width"] for r in varied] == [60, 110, 160], "v54 only actual K changes")
                contrasts["many" if split else "one"] = dict(
                    pairs=total(varied, "n"), old=by_arm(varied, "old"),
                    old_vs_cheaper=by_arm(varied, "old_vs_cheaper"),
                    by_width={str(r["width"]): by_arm([r], "old_vs_cheaper") for r in varied})
            out[key]["vary_cheaper_count"] = contrasts
    return out


def lookup(p):
    cells = p.json("55")["cells"]
    high = [r for r in cells if r["width"] and r["changed"]]
    low = [r for r in cells if r["width"] and not r["changed"]]
    require(total(high, "n") == total(low, "n") == 18, "v55 optional")
    out = {"55": dict(pairs_per_regime=total(high, "n"), stable_direct=by_arm(low, "direct"),
                      changed_lookup=by_arm(high, "lookup"), changed_old=by_arm(high, "old"))}
    cells = p.json("56")["cells"]
    terms = {}
    for t in (1, 3):
        rows = [r for r in cells if r["changed"] and r["start"] == "optional" and r["tickets"] == t]
        require({(r["width"], r["low_count"]) for r in rows} == {(40, 2), (40, 8), (320, 2), (320, 8)},
                "v56 voluntary grid")
        terms[str(t)+"/4"] = dict(pairs=total(rows, "n"), lookup=by_arm(rows, "lookup"),
                                  direct=by_arm(rows, "direct"))
    out["56"] = terms
    return out


def relay(p):
    out = {}
    for v, entries in (("57", 20), ("58", 47)):
        data = p.json(v)
        rows = [r for r in data["cells"] if r["changed"] and r["entries"] == entries]
        methods, cheaper = ((8, 16), (3, 5)) if v == "57" else ((16, 40), (1, 8))
        require(len(rows) == 4 and {(r["methods"], r["cheaper"]) for r in rows}
                == {(n, k) for n in methods for k in cheaper}, "relay grid")
        require(all(0 < r["cheaper"] < r["methods"] for r in rows), "open routes")
        out[v] = dict(histories=data["admissions"], pairs=total(rows, "n"), joint=total(rows, "joint"),
                      old=by_arm(rows, "old"), old_vs_better_state=by_arm(rows, "vs_cheaper"),
                      paid_old=by_arm(rows, "paid_old"))
    data = p.json("59")
    require(data["stop_relay_scaling"], "v59 stop")
    rows = [data["cells"][k] for k in ("present", "absent")]
    out["59"] = dict(histories=data["admissions"], assigned_pairs=total(rows, "pairs"),
                     delivered=by_arm(rows, "delivered"), obsolete_vs_success=by_arm(rows, "old_vs_success"))
    return out


def build():
    p = Public()
    index = p.register()
    values = early(p)
    values.update({"47": recurrence(p), "48": crossed(p)})
    values.update(interrupted(p))
    values.update({"50": distant(p), "51": hints(p)})
    for section in (combinations, lookup, relay):
        values.update(section(p))
    require(list(values) == VERSIONS, "incomplete scope")
    return dict(studies=index, results=values, sources_sha256=p.files)


if __name__ == "__main__":
    result = build()
    if sys.argv[1:] == ["--emit"]:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        require(len(sys.argv) == 1, "optional --emit only")
        require(result == json.loads((HERE/"counts.json").read_bytes()), "published counts or sources changed")
        print("OK: all 18 registrations, published denominators and matched cost checks")
