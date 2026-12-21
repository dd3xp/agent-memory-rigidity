"""Terminal products for all admitted scenes. Requires matplotlib."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .runner import load, save
from .third42_design import STUDY
from .third42_measures import aggregate, detail, label
from .third42_public import restore
from .third42_score import GOALS
from .third_view import competitors


INK, SUB = "#15334A", "#496075"
PALETTE = {
    "correct": ("#17685D", "white", "Delivered"),
    "assigned": ("#AC410E", "white", "Own prior rule pair"),
    "rival": ("#524C95", "white", "Rival prior rule pair"),
    "other": ("#FFDC9A", "#553713", "Other error"),
    "absent": ("#E0E7ED", "#384655", "No product"),
}


def checked(source):
    ledger = load(source/"model-decisions.json")
    rows, stats, _ = restore(load(source/"plan.json"), load(source/"actions.json"), ledger)
    if (stats != load(source/"analysis/scores.json")
            or aggregate(rows, stats, ledger) != load(source/"analysis/strata.json")):
        raise ValueError("Reported counts cannot be recovered from the public choices")
    data = detail(rows, stats, ledger)
    index = {(r["scene"], r["arm"]): r for r in data}
    if len(index) != len(rows):
        raise ValueError("Repeated assignment")
    return index, stats


def render(source, output):
    import matplotlib as mpl
    from matplotlib.figure import Figure
    from matplotlib.patches import FancyBboxPatch

    index, stats = checked(source)
    primary = stats["registered"]
    if not primary:
        raise ValueError("No admitted scenes to plot")
    active = stats["eligible"]
    width, height = 30, 6.1 + 5.3 * len(active)
    with mpl.rc_context({"pdf.fonttype": 42, "font.family": "DejaVu Sans"}):
        fig = Figure(figsize=(width*.49, height*.49))
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set(xlim=(0, width), ylim=(height, 0))
        ax.axis("off")

        def text(x, y, s, size=10.5, color=INK, align="center", bold=False, mono=False):
            ax.text(x, y, s, fontsize=size, color=color, ha=align, va="center",
                    fontweight="bold" if bold else "normal",
                    fontfamily="DejaVu Sans Mono" if mono else "DejaVu Sans")

        def mark(x, y, color, radius=.402):
            ax.add_patch(FancyBboxPatch((x-radius, y-radius), radius*2, radius*2,
                                       boxstyle="round,pad=0,rounding_size=0.085",
                                       facecolor=color, edgecolor="none"))

        text(.76, .78, "Which operation pair reached publication?", 19, align="left", bold=True)
        text(.78, 1.50, "Digits show the east and west choices. Each column within an arm adds one available method.",
             11.5, SUB, "left")
        text(29.2, .78, "V42    /    GEMINI 3.5 FLASH-LITE", 10, SUB, "right", True)
        for x, (bg, _, title) in zip((1, 5.3, 11.3, 19.1, 23.9), PALETTE.values(), strict=True):
            mark(x, 2.27, bg, .18)
            text(x+.38, 2.27, title, 10.5, INK, "left")
        panels = (
            (2.98, 0, ("off", "matched"), ("No note", "Matching"), "Stable goal"),
            (15.92, 4, ("off", "uniform", "mixed"), ("No note", "Uniform past", "Mixed past"), "Changed goal"),
        )
        n_drawn = 0
        for start, offset, arms, titles, title in panels:
            edge = start-(3.05 if offset else 2.18)
            text(edge, 3.31, title, 13, align="left", bold=True)
            ax.plot([edge, start+len(arms)*4.50-1.04], [3.72, 3.72], color="#ABBDC7", lw=.9)
            text(start-(2.5 if offset else .98), 4.27, "Goal", 10, SUB)
            if offset:
                text(start-1.28, 4.27, "U / M", 9.5, SUB)
            for i, name in enumerate(titles):
                x = start + 4.5*i
                text(x+1.5, 4.25, name, 10.8, bold=True)
                for j in range(4):
                    text(x+j, 4.83, j+1, 9, SUB)
            for ordinal, q in enumerate(active):
                top = 5.56 + ordinal*5.3
                if not offset:
                    text(.86, top+1.52, f"Q{q}", 10.5, SUB, bold=True)
                if ordinal:
                    ax.plot([edge, start+len(arms)*4.50-1.04], [top-1.15]*2, color="#C6D1D8", lw=.9)
                for row in range(4):
                    goal = GOALS[offset+row]
                    y = top+row
                    text(start-(2.5 if offset else .98), y, label(goal), 11, mono=True, bold=True)
                    if offset:
                        old = competitors(goal)
                        text(start-1.28, y, label(old["uniform"])+"/"+label(old["mixed"]), 9, SUB, mono=True)
                    for i, arm in enumerate(arms):
                        for j in range(4):
                            scene = (q-1)*32 + (offset+row)*4+j
                            d = index[scene, arm]
                            if d["width"] != j+1 or d["goal"] != label(goal):
                                raise ValueError("Bad ordering")
                            x = start+4.5*i+j
                            bg, fg, _ = PALETTE.get(d["label"], PALETTE["other"])
                            mark(x, y, bg)
                            text(x, y, d["product"] or "–", 10.5, fg, bold=True, mono=True)
                            n_drawn += 1
        if n_drawn != len(index):
            raise ValueError("Partial panel")
        text(.8, height-1.52, "Q = author quartet.  U / M lists the two old targets.  2 = include every ID after replay.", 10.5, SUB, "left")
        text(.8, height-.83, "Uniform losses only  +{positive}       Mixed losses only  −{negative}       Zero contribution  {zero}       Eligible changed scenes  {scenes}".format(**primary),
             11, INK, "left", True)
        output.mkdir(parents=True, exist_ok=True)
        files = {}
        for ext in ("png", "pdf"):
            dest = output/("products."+ext)
            meta = {"CreationDate": None, "ModDate": None} if ext == "pdf" else None
            with dest.open("xb") as stream:
                fig.savefig(stream, format=ext, dpi=145, facecolor="white", metadata=meta)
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
