"""Plot all terminal products from the bounded public inputs. Requires matplotlib."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .bound41_design import ARMS, STUDY
from .bound41_measures import aggregate
from .bound41_public import restore
from .runner import load, save

PALETTE = {
    "correct": ("✓", "#196959", "white", "Correct"),
    "west": ("W", "#A93E0B", "white", "West wrong"),
    "east": ("E", "#504A97", "white", "East wrong"),
    "both": ("2", "#FFDA91", "#402F22", "Both wrong"),
    "absent": ("–", "#E3E8EC", "#334657", "No product"),
}
INK, SUB = "#192F43", "#425970"


def checked(source):
    _, stats = restore(*(load(source / f"{key}.json") for key in ("plan", "actions", "model-decisions")))
    tables = aggregate(stats)
    if (stats != load(source/"analysis/scores.json") or tables != load(source/"analysis/strata.json")):
        raise ValueError("Mismatch between graph and reported counts")
    return stats, tables


def render(source, output):
    import matplotlib as mpl
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    stats, tables = checked(source)
    scores = tables["all"]
    exact = stats["registered"]
    counts = scores["changed"]
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = Figure(figsize=(11.6, 8.8))
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set(xlim=(0, 116), ylim=(0, 88))
        ax.set_axis_off()

        def label(x, y, s, size=11, color=INK, weight="normal", align="left"):
            ax.text(x, y, s, fontsize=size, color=color, va="center", ha=align, weight=weight)

        label(5, 83.4, "Does the error follow the saved workflow?", 20, weight="bold")
        label(5, 79.4, "Gemini 3.5 Flash-Lite    /    32 scenes    /    4 isolated decisions per scene    /    8 authors", 11, SUB)
        for j, (symbol, bg, fg, desc) in enumerate(PALETTE.values()):
            x = (5, 23, 45, 66, 88)[j]
            ax.add_patch(Rectangle((x, 72.9), 3.6, 3.0, color=bg))
            label(x+1.8, 74.4, symbol, 11, fg, "bold", "center")
            label(x+4.7, 74.4, desc, 10.5)

        positions = {(s["block"], s["target"], s["width"]): s for s in stats["scenes"]}
        for panel in (1, 2):
            top = 68.5 - 22.2*(panel-1)
            label(5, top, f"Fileset {panel}", 12, INK, "bold")
            for i, name in enumerate(("No note", "Matched note", "A  ·  west stale", "B  ·  east stale")):
                label(5, top-6.4-i*3.5, name, 11)
            for goal in range(4):
                start = 24.5 + goal*22.3
                label(start+9.8, top, f"Goal {goal:02b}", 11.5, INK, "bold", "center")
                for width in range(1, 5):
                    scene = positions[panel, goal, width]
                    x = start+(width-1)*5
                    label(x+2.3, top-2.9, width, 10, SUB, align="center")
                    for i, arm in enumerate(ARMS):
                        cell = scene["arms"][arm]
                        y = top-6.4-i*3.5
                        symbol, bg, fg, _ = PALETTE[cell["product"]]
                        ax.add_patch(Rectangle((x, y-1.53), 4.65, 3.06, color=bg, linewidth=0))
                        label(x+2.325, y, symbol, 11.5, fg, "bold", "center")

        label(5, 25, "Columns 1–4 give the number of methods. Each goal sets the east and west processing orders.", 10.5, SUB)
        label(5, 21.8, "0 = replay then select.   1 = select then replay.   All scenes start with an inspected catalog.", 10.5, SUB)
        ax.plot([5, 111], [18.5, 18.5], color="#CAD5DC", lw=1)
        label(5, 14.6, "No-note deliveries", 10.5, SUB)
        label(31, 14.6, "Own / rival errors¹", 10.5, SUB)
        label(59, 14.6, "Directional score", 10.5, SUB)
        label(88, 14.6, "Exact two-sided p", 10.5, SUB)
        data = [(5, str(stats["opportunities"])+" / 32"), (31, f'{counts["own"]} / {counts["rival"]}'),
                (59, f'{exact["net"]:+d} / 64'), (88, f'{exact["two_sided_p"]:.4g}')]
        for x, value in data:
            label(x, 10.7, value, 16, weight="bold")
        label(5, 5, "¹ Only where No note delivered. Own errors are W under A or E under B. Rival errors reverse the pairing.", 10.5, SUB)
        output.mkdir(parents=True, exist_ok=True)
        files = {}
        for ext in ("png", "pdf"):
            dest = output / ("products."+ext)
            meta = {"CreationDate": None, "ModDate": None} if ext == "pdf" else None
            with dest.open("xb") as stream:
                fig.savefig(stream, format=ext, dpi=160, facecolor="white", metadata=meta)
            files[dest.name] = digest(dest.read_bytes())
        fig.clear()
    inputs = ("plan.json", "actions.json", "model-decisions.json", "analysis/scores.json", "analysis/strata.json")
    save(output/"manifest.json", dict(study=STUDY, files=files, matplotlib=mpl.__version__,
         sources={k: digest((source/k).read_bytes()) for k in inputs}))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
