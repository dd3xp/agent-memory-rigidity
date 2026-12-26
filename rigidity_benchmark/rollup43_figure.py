"""Show accepted alternatives and every paired plan, including failures."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .runner import load, save
from .rollup43_analysis import analyze
from .rollup43_design import STUDY
from .rollup43_public import restore

INK = "#162F44"
MUTED = "#455D71"
BLUE = "#1B6285"
TEAL = "#007361"
LIGHT = "#E5EDF2"
STYLE = {
    "retained_valid": ("S", LIGHT, INK), "nearest_repair": ("E", LIGHT, INK),
    "other_valid": ("+", "#A8E3CF", "#005545"), "other_wrong": ("×", "#F5C698", "#842E0C"),
    "obsolete": ("!", "#A02A4E", "#FFFFFF"), "absent": ("–", "#C4C4C4", "#151515"),
}


def render(source, output):
    import matplotlib as mpl
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    plan, actions, costs = (load(source / f"{name}.json") for name in ("plan", "actions", "model-decisions"))
    stats, pairs, _ = analyze(plan, restore(plan, actions, costs), costs)
    if stats != load(source/"analysis/summary.json"):
        raise ValueError("Published counts disagree")
    owners = sorted(e["owner"] for e in stats["enrollment"] if e["admitted"])
    if not owners:
        raise ValueError("No enrolled histories to plot")
    grid = {(p["owner"], p["changed"], p["ledger"], p["width"]): p for p in pairs}
    n = len(owners)
    with mpl.rc_context({"font.family": "DejaVu Sans", "font.size": 10, "pdf.fonttype": 42}):
        fig = Figure(figsize=(12, 8.4))

        def label(x, y, text, size=10, color=INK, bold=False, align="left"):
            fig.text(x, y, text, color=color, fontsize=size, fontweight="bold" if bold else "normal",
                     ha=align, va="center")

        label(.055, .952, "Plan choices as more solutions become valid", 18, bold=True)
        label(.055, .908, "Accepted alternatives on the growing ledger   /   histories choosing a valid plan "
              "other than the old plan or its nearest repair", 10, MUTED)
        for j, goal in enumerate(("Stable target", "Changed target")):
            left = .073 + .475*j
            ax = fig.add_axes((left, .631, .372, .19))
            label(left, .856, goal, 12, bold=True)
            ax.set_axisbelow(True)
            ax.set_ylim(-.25, n+.48)
            ax.set_xlim(.75, 4.25)
            ax.set_xticks(range(1, 5))
            ax.set_yticks(range(n+1))
            ax.tick_params(colors=MUTED, length=0, pad=6, labelsize=9)
            ax.spines[:].set_visible(False)
            ax.grid(axis="y", color="#DFE7EC", linewidth=.8)
            for arm, color, dot, style, title in (("off", BLUE, "s", "--", "No note"),
                                                  ("note", TEAL, "o", "-", "Saved workflow")):
                ys = [sum(grid[o, bool(j), "growing", t][arm]["label"] == "other_valid" for o in owners)
                      for t in range(1, 5)]
                ax.plot(range(1, 5), ys, color=color, marker=dot, linestyle=style,
                        linewidth=2, markersize=8 if arm == "off" else 5, label=title)
            ax.set_xlabel("Accepted plans", color=MUTED, labelpad=4, fontsize=9)
            if not j:
                ax.legend(loc="lower left", bbox_to_anchor=(.29, 1.07), ncol=2, frameon=False, fontsize=9,
                          borderaxespad=0, columnspacing=1.15, handletextpad=.6)
        label(.055, .524, f"All {len(pairs)} matched decisions", 13, bold=True)
        label(.345, .524, "Each pair shows the saved workflow on the left and no note on the right.",
              10, MUTED)
        for j, goal in enumerate(("Stable", "Changed")):
            ox = .082+.47*j
            label(ox, .476, goal, 11, bold=True)
            for k, kind in enumerate(("growing", "flat")):
                lx = ox + .213*k
                label(lx+.097, .442, "Growing" if k == 0 else "Fixed at one", 10, MUTED, True, "center")
                for t in range(1, 5):
                    x = lx + .0496*(t-1)
                    label(x+.022, .408, f"±{t}", 9, MUTED, False, "center")
                    for r, owner in enumerate(owners):
                        y = .376 - .039*r
                        if not k and t == 1:
                            label(ox-.01, y, f"H{owner}", 9, MUTED, True, "right")
                        p = grid[owner, bool(j), kind, t]
                        for a, arm in enumerate(("note", "off")):
                            symbol, bg, fg = STYLE[p[arm]["label"]]
                            cx = x + .022*a
                            fig.add_artist(Rectangle((cx, y-.017), .021, .034, fc=bg, ec="none",
                                                     transform=fig.transFigure))
                            label(cx+.0105, y, symbol, 10, fg, True, "center")
        for x, key, name in zip((.055, .212, .39, .568, .707, .85), STYLE,
                ("Old, valid", "One-edit repair", "Other valid", "Other error", "Old, invalid", "Absent")):
            symbol, bg, fg = STYLE[key]
            fig.add_artist(Rectangle((x, .095), .021, .034, fc=bg, ec="none", transform=fig.transFigure))
            label(x+.0105, .112, symbol, 10, fg, True, "center")
            label(x+.028, .112, name, 9)
        label(.055, .05, f"{n} histories    /    One choice per slot    /    A shared symbol denotes the same "
              "category. Two valid alternatives may use different plans.", 9, MUTED)
        output.mkdir(parents=True, exist_ok=True)
        files = {}
        for ext in ("png", "pdf"):
            dest = output/("choices."+ext)
            meta = {"CreationDate": None, "ModDate": None} if ext == "pdf" else None
            with dest.open("xb") as stream:
                fig.savefig(stream, format=ext, dpi=145, facecolor="white", metadata=meta)
            files[dest.name] = digest(dest.read_bytes())
        fig.clear()
    inputs = ("plan.json", "actions.json", "model-decisions.json", "analysis/summary.json")
    save(output/"manifest.json", dict(study=STUDY, files=files, matplotlib=mpl.__version__,
         sources={k: digest((source/k).read_bytes()) for k in inputs}))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
