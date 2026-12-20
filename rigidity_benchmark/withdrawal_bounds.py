"""Offline identification bounds for three old-note policies on the v14 assignment grid."""
from argparse import ArgumentParser
from itertools import product
from pathlib import Path

from research.build_reuse import digest
from .localization_design import INPUTS
from .persistence_design import ARMS, BLOCKS, EVALUATIONS, MENU, STUDY
from .repair_access_report import write_csv
from .runner import load, save

CONTRASTS = {
    "always_minus_bare": ("always", "bare"),
    "gate_minus_bare": ("gate", "bare"),
    "once_minus_bare": ("once", "bare"),
    "gate_minus_always": ("gate", "always"),
    "once_minus_always": ("once", "always"),
    "gate_minus_once": ("gate", "once"),
}
SCENARIOS = ("aligned", "outdated")


def observed(edge):
    result = edge["result"]
    delivered = edge["stop"] == "published"
    if (not edge["stop"] or delivered != result["exact"]
            or delivered != (result["status"] == "published")):
        raise ValueError("Unresolved or inconsistent outcome")
    return int(delivered)


def bounds(bare, once, keep, rejected):
    """An unobserved last decision has one binary outcome shared by every policy that uses it."""
    if any(type(v) is not int or v not in (0, 1) for v in (bare, once)) or type(rejected) is not bool:
        raise ValueError("Missing observed outcome or rejection")
    if keep is not None and (type(keep) is not int or keep not in (0, 1)):
        raise ValueError("Invalid outcome")
    possibilities = []
    for last in ((0, 1) if keep is None else (keep,)):
        row = dict(bare=bare, once=once, gate=once if rejected else last, always=last)
        row.update({name: row[left]-row[right] for name, (left, right) in CONTRASTS.items()})
        possibilities.append(row)
    return {name: [min(r[name] for r in possibilities), max(r[name] for r in possibilities)]
            for name in possibilities[0]}


def paths(branch, arm):
    second, endings = branch["second"], branch["finals"]
    trail = second["result"]["trace"]
    reject = bool(trail and trail[-1]["status"] == "rejected" and trail[-1].get("reason") == "incorrect_release")
    if second["stop"]:
        if endings or reject:
            raise ValueError("Invalid terminal prefix")
        value = observed(second)
        return value, value, False, value, second["result"]["charged_work"]
    if arm == "outdated":
        keys = {"withdraw", "keep"} if reject else {"withdraw"}
        terminal = "withdraw"
    else:
        keys = {arm}
        terminal = arm
    if set(endings) != keys:
        raise ValueError("Observed branch missing or assigned to a different state")
    once = observed(endings[terminal])
    keep = observed(endings["keep"]) if "keep" in endings else None
    return once, keep, reject, 0, endings[terminal]["result"]["charged_work"]


def rejection_delta(branch, rejected):
    if not rejected:
        # The policy paths coincide even when neither path was sampled.
        return 0
    endings = branch["finals"]
    if "keep" not in endings:
        return None
    return (endings["withdraw"]["result"]["charged_work"]
            - endings["keep"]["result"]["charged_work"])


def paired_rows(report):
    all_sites = set(product(range(1, BLOCKS+1), ("A", "B"), MENU))
    if (report["study"] != STUDY or len(report["episodes"]) != EVALUATIONS
            or report["inspection_blocks"] != BLOCKS):
        raise ValueError("Unexpected study or assignment count")
    seen = set()
    for episode in sorted(report["episodes"], key=lambda e: e["folder"]):
        fields = {k: episode[k] for k in ("folder", "block", "current", "panel", "level")}
        key = (fields["block"], fields["current"], (fields["panel"], fields["level"]))
        if key not in all_sites or fields["folder"] in seen:
            raise ValueError("Repeated or unplanned assignment")
        all_sites.remove(key)
        seen.add(fields["folder"])
        arms = episode["branches"]
        if set(arms) != set(ARMS) or not episode["inspection"]["used"] or episode["inspection"]["missing"]:
            raise ValueError("Missing note or voluntary inspection")
        bare, _, _, bare_immediate, bare_work = paths(arms["bare"], "bare")
        for arm in SCENARIOS:
            once, keep, rejected, immediate, work = paths(arms[arm], arm)
            ranges = bounds(bare, once, keep, rejected)
            yield fields | dict(condition=arm, rejected=int(rejected), missing_keep=int(keep is None),
                                bare_immediate=bare_immediate, immediate=immediate,
                                bare_work=bare_work, once_work=work,
                                gate_minus_always_work=rejection_delta(arms[arm], rejected), ranges=ranges)


def totals(rows):
    changes = [r["gate_minus_always_work"] for r in rows]
    return dict(gate_minus_always_work=None if None in changes else sum(changes),
                unknown_work_differences=changes.count(None),
                n=len(rows), blocks=len({r["block"] for r in rows}),
                **{k: sum(r[k] for r in rows) for k in (
                    "bare_immediate", "immediate", "rejected", "missing_keep", "bare_work", "once_work")},
                ranges={k: [sum(r["ranges"][k][i] for r in rows) for i in range(2)]
                        for k in rows[0]["ranges"]})


def grid(rows):
    return {s: totals([r for r in rows if r["condition"] == s]) for s in SCENARIOS}


def summary(rows):
    by = {}
    for k in ("block", "current", "level"):
        by[k] = {str(v): grid([r for r in rows if r[k] == v]) for v in sorted({r[k] for r in rows})}
    menus = {f"{p}-{n}": grid([r for r in rows if r["panel"] == p and r["level"] == n]) for p, n in MENU}
    return dict(source=STUDY, inference="exploratory, finite observed branches",
                assignments=len({r["folder"] for r in rows}), total=grid(rows), by=by, menus=menus,
                shared="A bare path is common to the two note sources. A missing keep outcome is shared by policies using that path.",
                units="Bounds on delivery counts or signed differences. Work for observed paths includes common prefix. Identical unobserved paths cancel only in differences.")


def derive(parent, output):
    path = parent/"result.json"
    if digest(path.read_bytes()) != INPUTS["result.json"]:
        raise ValueError("Modified parent results")
    rows = list(paired_rows(load(path)))
    overview = summary(rows)
    flat = [{k: v for k, v in r.items() if k != "ranges"} | {
            name+"_"+suffix: x for name, interval in r["ranges"].items()
            for suffix, x in zip(("min", "max"), interval, strict=True)} for r in rows]
    output.mkdir(parents=True, exist_ok=False)
    write_csv(output/"assignments.csv", flat)
    save(output/"bounds.json", overview)
    save(output/"manifest.json", dict(parent=STUDY, result_sha256=INPUTS["result.json"], model_calls=0,
         outputs={f.name: digest(f.read_bytes()) for f in sorted(output.iterdir())}))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("v14", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    derive(args.v14, args.output)
