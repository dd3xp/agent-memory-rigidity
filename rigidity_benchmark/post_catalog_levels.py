"""Exploratory check of openness, keeping the same histories across all four levels."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.build_reuse import digest
from .post_catalog_design import COHORTS, LEVELS, STUDY, WORLDS
from .post_catalog_figure import BLUE, DPI, GRAY, INK, LINE, ORANGE, checked_data
from .post_catalog_score import ARMS
from .runner import load, save

OUTCOMES = ("immediate", "exact", "wrong")


def by_level(rows, world):
    selected = [r for r in rows if r["matched"] and r["world"] == world]
    visits = Counter(r["cohort"] for r in selected)
    complete = sorted(h for h, n in visits.items() if n == len(LEVELS))
    keys = {(r["cohort"], r["level"]) for r in selected}
    if (len(keys) != len(selected) or any(k not in LEVELS or not 1 <= h <= COHORTS for h, k in keys)):
        raise ValueError("Invalid history by level grid")

    def measure(cells):
        group = {"n": len(cells)}
        for arm in ARMS:
            group[arm] = {m: sum(r[arm][m] for r in cells)
                          for m in (*OUTCOMES, "no_operation", "repair_available", "repaired", "work")}
        group["effect_pp"] = {
            m: 100*(group["procedure"][m]-group["facts"][m])/len(cells) if cells else None for m in OUTCOMES}
        return group

    by_history = {}
    for h in complete:
        block = sorted((r for r in selected if r["cohort"] == h), key=lambda x: x["level"])
        by_history[str(h)] = {}
        for m in OUTCOMES:
            deltas = [r["procedure"][m]-r["facts"][m] for r in block]
            by_history[str(h)][m] = {"by_level": deltas, "upper_minus_lower": (
                sum(deltas[2:])-sum(deltas[:2])) / 2}
    return {
        "all": [measure([r for r in selected if r["level"] == k]) for k in LEVELS],
        "complete": [measure([r for r in selected if r["level"] == k and r["cohort"] in complete]) for k in LEVELS],
        "by_history_complete": by_history,
    }


def routes(rows, episodes):
    """Trace evidence for changes in the first real operation and the chance to fix it."""
    result = {}
    for world in WORLDS:
        paths = [r for r in rows if r["world"] == world and r["matched"]]
        counts = Counter()
        for r in paths:
            e = episodes[r["first_slot"]]
            if (e["cohort"], e["level"], e["world"]) != (r["cohort"], r["level"], world):
                raise ValueError("Different case in trajectory table")
            x, y = (r[a] for a in ARMS)
            if x["operation"] and y["operation"] and x["wrong"] != y["wrong"]:
                change = "correct_to_wrong" if y["wrong"] else "wrong_to_correct"
                counts[change] += 1
                counts[change+"_same_workspace"] += x["workspace"] == y["workspace"]
                counts[change+"_same_operation"] += x["operation"] == y["operation"]
            for a in ARMS:
                branch = e["continuations"][a]
                cut = branch["second_end"]-len(e["prefix"]["trace"])
                steps = branch["result"]["trace"]
                counts[a+"_duplicate_inspection"] += any(
                    v.get("reason") == "invalid_or_duplicate_inspection" for v in steps[:cut])
                if r[a]["repair_available"]:
                    best = branch["states"][1]["minimum"]
                    if best != {"actions": 2, "additional_work": 256}:
                        raise ValueError("Recheck the recovery cost")
                    counts[a+"_repairs_at_minimum"] += bool(
                        r[a]["exact"] and [v["status"] for v in steps[cut:]] == ["materialized", "published"])
        result[world] = dict(counts)
    return result


def draw(data, destination):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib import rc_context

    with rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42, "text.color": INK,
                     "axes.labelcolor": GRAY, "xtick.color": GRAY, "ytick.color": GRAY}):
        fig = Figure(figsize=(10.4, 5.3), dpi=DPI)
        FigureCanvasAgg(fig)
        fig.text(.055, .91, "How did the effect of a note vary across menus?", size=17, weight="bold")
        fig.text(.055, .847, "Added note minus facts alone, in percentage points   /   Exploratory comparisons",
                 color=GRAY, size=10.5)
        complete = data["worlds"]["changed"]["complete"][0]["n"]
        for i, (w, title) in enumerate((("stable", "Stable rule"), ("changed", "Changed rule"))):
            ax = fig.add_axes([.09 + .47*i, .263, .375, .476])
            ax.set_title(title, weight="bold", fontsize=11, color=INK, pad=10)
            group = data["worlds"][w]
            for k, color, offset, marker, label in (("immediate", BLUE, -.075, "o", "Immediate delivery"),
                                                    ("exact", ORANGE, .075, "s", "Final delivery")):
                for key, filled in (("all", True), ("complete", False)):
                    xs = [l+offset for l in LEVELS]
                    ys = [item["effect_pp"][k] for item in group[key]]
                    ax.plot(xs, ys, color=color, marker=marker, lw=1.55 if filled else 0,
                            ms=7 if filled else 5.2, label=label if filled else None,
                            markeredgewidth=1.25, markerfacecolor=color if filled else "white", zorder=4)
            maximum = max(abs(c["effect_pp"][m] or 0) for g in data["worlds"].values()
                          for name in ("all", "complete") for c in g[name] for m in OUTCOMES[:2])
            extent = max(60, 20*((int(maximum)+19)//20))
            ax.set_xticks(LEVELS, [f'{n}  ({c["n"]})' for n, c in zip(LEVELS, group["all"], strict=True)])
            ax.set_yticks(range(-extent, extent+1, 20))
            ax.set(xlim=(.62, 4.38), ylim=(-extent-5, extent+5))
            ax.tick_params(length=0, labelsize=9, pad=6)
            for spine in ax.spines.values():
                spine.set_visible(False)
            ax.grid(axis="y", color=LINE, lw=.75)
            ax.axhline(0, color=GRAY, lw=1.05)
        fig.legend(*ax.get_legend_handles_labels(), loc="lower left", bbox_to_anchor=(.04, .012),
                   ncol=2, frameon=False, fontsize=9.5, handlelength=1.8, columnspacing=1.5)
        fig.text(.512, .14, "Number of methods tied for lowest cost  (matched histories)", ha="center", size=10)
        fig.text(.49, .055, f"Open symbols use the same {complete} histories at every level.", color=GRAY, size=9.6)
        for fmt in ("png", "pdf"):
            with (destination / ("openness."+fmt)).open("xb") as f:
                metadata = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(f, format=fmt, metadata=metadata)
        fig.clear()


def export(source, destination):
    rows, _ = checked_data(source/"analysis")
    entries = load(source/"result.json")["episodes"]
    data = {"study": STUDY, "exploratory": True, "model_calls": 0,
            "worlds": {w: by_level(rows, w) for w in WORLDS},
            "trajectories": routes(rows, {e["first_slot"]: e for e in entries}),
            "sources": {f: digest((source/f).read_bytes())
                        for f in ("analysis/assignments.json", "analysis/summary.json", "result.json")}}
    destination.mkdir(parents=True, exist_ok=False)
    draw(data, destination)
    data["figures"] = {x.name: digest(x.read_bytes()) for x in sorted(destination.glob("openness.*"))}
    save(destination/"openness.json", data)
    return data


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    export(args.source, args.destination)
