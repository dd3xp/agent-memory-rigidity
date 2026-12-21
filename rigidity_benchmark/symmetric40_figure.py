"""Plot every paired decision with its actual terminal product. Requires matplotlib."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import canonical, digest
from .symmetric40_design import STUDY
from .symmetric40_measures import stratify
from .symmetric40_public import details, restore
from .symmetric40_design import ARMS
from .runner import load, save

PALETTE = {
    "target": ("T", "#197065", "white", "Correct"),
    "A": ("A", "#AC481A", "white", "West wrong"),
    "B": ("B", "#514999", "white", "East wrong"),
    "repeat": ("I", "#F4D38D", "#182F41", "Both wrong, rebuilt"),
    "direct": ("D", "#F7EDDD", "#253747", "Direct retry"),
    "absent": ("-", "#E5E8ED", "#334357", "No product"),
}
INK, SUB = "#192F43", "#425970"


def checked(source):
    plan = load(source / "plan.json")
    actions, ledger = load(source / "actions.json"), load(source / "model-decisions.json")
    rows, scores, _ = restore(plan, actions, ledger)
    stats = stratify(list(details(plan, rows, ledger, actions["pipe_required"])), scores)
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
    primary = scores["registered"]
    panels = sorted({c["panel"] for c in stats["cases"]})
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

        text(45, 697, "Two competing workflows after the same failed check", 21, "bold")
        text(45, 655, "Each row shows four separate decisions. T is the requested product. "
             "A and B each repair just one field of the rejected file.", 12, color=SUB)
        for j, panel in enumerate(panels):
            x = 700 - len(panels)*166 + 166 + j*332
            group = sorted((c for c in stats["cases"] if c["panel"] == panel),
                           key=lambda c: (c["width"], c["target"]))
            if len(group) != 8:
                raise ValueError("Missing complementary target or menu")
            text(x, 598, f'Files {panel+1}     /     Author group {panel//2+1}',
                 12, "bold", ha="center")
            offsets = (-128, -70, -15, 38, 90, 127)
            for dx, name in zip(offsets, ("Width", "Goal", "Off", "Match", "A", "B"), strict=True):
                text(x+dx, 561, name, 10, "bold", SUB, "center")
            for i, c in enumerate(group):
                y = 525 - 37*i - 6*(i//2)
                if i % 2 == 0:
                    ax.add_patch(Rectangle((x-153, y-54), 306, 71, facecolor="#F5F7F9", linewidth=0))
                text(x+offsets[0], y, str(c["width"]), 11, color=SUB, ha="center")
                text(x+offsets[1], y, format(c["target"], "02b"), 11, "bold", ha="center")
                for dx, arm in zip(offsets[2:], ARMS, strict=True):
                    tile(x+dx, y, c["route"][arm])
        for x, key in zip((55, 224, 430, 640, 915, 1140), PALETTE, strict=True):
            tile(x, 185, key)
            text(x+23, 185, PALETTE[key][-1], 11)
        r = stats["direction"]
        text(45, 115, f"Directional score    {primary['net']:+d} / {2*primary['n']}       "
             f"Exact two-sided p = {primary['two_sided_p']:.4g}       "
             f"Full crossovers    {r['histogram']['2']} forward, {r['histogram']['-2']} reverse", 13, "bold")
        text(45, 65, f"Off delivered in {r['shared_success']} of {r['n']} scenes. "
             f"Against this shared reference, A and B lost {r['losses']} deliveries and rescued {r['rescues']}. "
             "Width counts distinct methods.", 12, color=SUB)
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
