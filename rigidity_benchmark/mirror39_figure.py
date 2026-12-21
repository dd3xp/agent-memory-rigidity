"""Plot every paired decision with its actual terminal product. Requires matplotlib."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import canonical, digest
from .mirror39_design import STUDY
from .mirror39_measures import stratify
from .mirror39_public import details, restore
from .mirror_correction import ARMS
from .runner import load, save

PALETTE = {
    "target": ("T", "#08776D", "white", "Target"),
    "both_wrong": ("W", "#A54319", "white", "Other goal"),
    "repeat": ("I", "#E4D3AE", "#253747", "Rebuilt rejection"),
    "direct": ("D", "#F6EDD8", "#253747", "Direct retry"),
    "opposite": ("X", "#63558C", "white", "Fourth order"),
    "absent": ("–", "#E6EAF0", "#334357", "No product"),
}
NAMES = ("No workflow", "Aligned workflow", "Stale workflow")
INK, SUB = "#192F43", "#425970"


def checked(source):
    plan = load(source / "plan.json")
    actions, ledger = load(source / "actions.json"), load(source / "model-decisions.json")
    rows, scores, _ = restore(plan, actions, ledger)
    stats = stratify(list(details(plan, rows, ledger, actions["pipe_required"])), scores, rows)
    for name, current in (("scores", scores), ("strata", stats)):
        if canonical(current) != canonical(load(source / "analysis" / (name + ".json"))):
            raise ValueError("Reconstructed paths and figure data disagree")
    if scores["registered"] is None:
        raise ValueError("No eligible subjects")
    return scores, stats


def render(source, output):
    import matplotlib as mpl
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle
    from matplotlib.transforms import Bbox

    scores, stats = checked(source)
    positions = {(t["panel"], t["width"], t["side"]): t["outcomes"] for t in scores["trios"]}
    panels = sorted({p for p, _, _ in positions})
    n = len(positions)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42, "text.usetex": False}):
        fig = Figure(figsize=(14, 7.45), dpi=160)
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set_xlim(0, 1400)
        ax.set_ylim(0, 745)
        ax.set_axis_off()
        labels = []

        def text(x, y, value, size=11, weight="normal", color=INK, ha="left"):
            labels.append(ax.text(x, y, value, fontsize=size, va="center", ha=ha,
                                  color=color, fontweight=weight))

        def tile(x, y, label):
            symbol, face, fg, _ = PALETTE[label]
            ax.add_patch(Rectangle((x-13, y-15), 26, 30, facecolor=face, linewidth=0))
            text(x, y, symbol, 10, "bold", fg, "center")

        text(45, 697, "Two possible repairs of the same rejected file", 21, "bold")
        text(45, 653, "Each column fixes the data and target. Adjacent columns exchange the two goal fields. "
             "The number above each pair counts distinct methods.", 11, color=SUB)
        for j, arm in enumerate(ARMS):
            text(45, 523-38*j, NAMES[j], 11, "bold")
            counts = stats["arms"][arm]["routes"]
            for x, label in ((1248, "target"), (1320, "both_wrong")):
                text(x, 523-38*j, f"{counts[label]}/{n}", 11, "bold", PALETTE[label][1], "center")
        text(1248, 570, "T", 11, "bold", PALETTE["target"][1], "center")
        text(1320, 570, "W", 11, "bold", PALETTE["both_wrong"][1], "center")
        for i, panel in enumerate(panels):
            start = 218 + i*248
            text(start+104, 606, f"Panel {panel+1}", 11, "bold", INK, "center")
            for width in range(1, 5):
                x = start + (width-1)*60
                text(x+14, 569, str(width), 10, "bold", SUB, "center")
                for side in range(2):
                    data = positions[panel, width, side]
                    for j, arm in enumerate(ARMS):
                        tile(x+28*side, 523-38*j, data[arm]["route"])
        for x, label in zip((60, 209, 392, 626, 820, 1038), PALETTE, strict=True):
            tile(x, 383, label)
            text(x+25, 383, PALETTE[label][3], 11)
        ax.plot([45, 1355], [343, 343], color="#CED6DB", lw=.9)
        text(45, 303, "Changes from no workflow", 15, "bold")
        for x, label in zip((412, 570, 730, 882, 1050, 1262),
                            ("W added", "W removed", "T lost", "T gained", "Only parameters", "Work difference"),
                            strict=True):
            text(x, 251, label, 10, "bold", SUB, "center")
        for i, arm in enumerate(("current", "stale")):
            comp = stats["comparisons"][arm]
            text(45, 212-i*39, NAMES[i+1], 11, "bold")
            for x, field in zip((412, 570, 730, 882, 1050, 1262),
                                ("exact_added", "exact_removed", "lost", "rescued", "parameter_only", "delta_work"),
                                strict=True):
                text(x, 212-i*39, f"{comp[field]:,}", 12, "bold", INK, "center")
        primary = scores["registered"]["primary"]
        text(45, 113, f"Primary    Stale workflow versus no workflow, W submissions     "
             f"{primary['old_shift']:+d} / {n}      |      Two-sided exact p = {primary['two_sided_p']:.4g}",
             12, "bold")
        text(45, 70, "W is the stale writer’s original goal. A W in another row denotes the same product, regardless of cause.", 10, color=SUB)
        text(45, 41, "Only parameters counts changed final orders on exactly the same executed route. Work difference sums paired charges in environment units.", 10, color=SUB)
        canvas.draw()
        boxes = []
        for label in labels:
            b = label.get_window_extent(canvas.get_renderer())
            if not Bbox.intersection(fig.bbox, b) or not fig.bbox.contains(*b.min) or not fig.bbox.contains(*b.max):
                raise ValueError("Text exceeds figure bounds")
            if any(p.overlaps(b) for p in boxes):
                raise ValueError("Overlapping label at " + label.get_text())
            boxes.append(b)
        for ext in ("png", "pdf"):
            file = output / ("repairs." + ext)
            metadata = {"CreationDate": None, "ModDate": None} if ext == "pdf" else {}
            with file.open("xb") as stream:
                fig.savefig(stream, format=ext, dpi=160, facecolor="white", metadata=metadata)
            files[file.name] = digest(file.read_bytes())
        fig.clear()
    inputs = ("plan.json", "actions.json", "model-decisions.json", "analysis/scores.json", "analysis/strata.json")
    save(output / "manifest.json", dict(study=STUDY, files=files, matplotlib=mpl.__version__,
         sources={k: digest((source/k).read_bytes()) for k in inputs}))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
