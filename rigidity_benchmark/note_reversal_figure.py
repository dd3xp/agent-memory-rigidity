"""Render all author-by-width opportunities without pooling studies."""
from argparse import ArgumentParser
from itertools import product
from pathlib import Path

from .note_reversal import analyze
from .runner import load

INK, SUBTLE = "#172f45", "#435e73"
STYLES = {
    "absent": ("#116e65", "#116e65", "A", "Stable control did not submit"),
    "wrong": ("#a63d16", "#a63d16", "W", "Stable control submitted a wrong product"),
    "other": ("white", "#687f90", "", "Other opportunity"),
    "outside": ("#e8eef2", "#e8eef2", "", "No opportunity"),
}


def style(pair):
    if pair["from_absent"]:
        return "absent"
    if pair["from_wrong"]:
        return "wrong"
    return "other" if pair["opportunity"] else "outside"


def render(releases, report, out):
    import matplotlib as mpl
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    data = analyze(releases)
    if load(report) != data:
        raise ValueError("Report differs from verified projections")
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = Figure(figsize=(14, 7.5), facecolor="white")
        FigureCanvasAgg(fig)
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set(xlim=(0, 140), ylim=(-25, 50))
        ax.set_axis_off()

        def label(x, y, s, size=10, color=INK, bold=False, align="left"):
            ax.text(x, y, s, fontsize=size, va="center", ha=align, color=color,
                    weight="bold" if bold else "regular")

        def tile(x, y, key):
            fill, edge, letter, _ = STYLES[key]
            ax.add_patch(Rectangle((x-1.27, y-1.22), 2.54, 2.44, facecolor=fill,
                                   edgecolor=edge, linewidth=1))
            label(x, y, letter, 9, "white", True, "center")

        label(3, 46, "When a helpful note coincides with a wrong product", 18, bold=True)
        label(3, 42, "A and W both require a stable delivery gained and a changed delivery lost to that writer's old product. "
              "Each column is one writer on one file panel.", 10, SUBTLE)
        for i, key in enumerate(STYLES):
            x = (4.3, 39, 87, 113)[i]
            tile(x, 37, key)
            label(x + 2.5, 37, STYLES[key][3], 9.5)

        def column(x, y, v, name):
            batch = data["studies"][v]
            t = batch["totals"]
            authors = sorted({p["writer"] for p in batch["pairs"]})
            pos = {a: x + i*2.86 for i, a in enumerate(authors)}
            label(x-1.3, y+5, name, 11, bold=True)
            for writer, center in pos.items():
                label(center, y+1, writer, 9, SUBTLE, align="center")
            cells = {(r["writer"], r["width"]): r for r in batch["pairs"]}
            for writer, w in product(authors, range(1, 5)):
                if (writer, w) in cells:
                    tile(pos[writer], y-3*w, style(cells[writer, w]))
                else:
                    label(pos[writer], y-3*w, "—", 9, SUBTLE, align="center")
            label(x-1.3, y-15.5, f"{t['forward']} cases   /   {t['opportunity']} opportunities", 10, bold=True)
            if max(pos.values()) + 1.27 > 138:
                raise ValueError("Writer would lie outside the plot")
            return x + len(authors)*2.86 + 3

        rows = [[("27", "v27   Original pairs"), ("28", "v28   Competing notes"),
                 ("34", "v34   Eight records"), ("36", "v36   Two examples")],
                [("35-empty", "v35   Empty"), ("35-masked", "v35   Masked"), ("35-full", "v35   Full")]]
        for y, groups in zip([27, 2], rows, strict=True):
            label(3, y+1, "Writer", 9, SUBTLE)
            for w in range(1, 5):
                label(3, y-3*w, f"{w} method" + ("s" if w > 1 else ""), 9, SUBTLE)
            x = 14.8
            for v, name in groups:
                x = column(x, y, v, name)

        label(94, 7, "Example   /   v27, writer 11, three methods", 11, bold=True)
        for offset, field in enumerate(["Rule", "No note", "Same note"]):
            label(94+offset*14, 2.5, field, 10, SUBTLE)
        for y, row in ((-1, ("Stable 10", "Absent", "10 correct")), (-5, ("Changed 00", "00 correct", "10 rejected"))):
            for offset, field in enumerate(row):
                label(94+offset*14, y, field, 10, bold=True)
        label(94, -11, "A dash means that width was never assigned.", 9.5, SUBTLE)

        label(3, -18, "An opportunity requires the no-note reference to fail under the stable rule and succeed under the changed rule. "
              "One reference serves both writers.", 9.5, SUBTLE)
        label(3, -21, "v35 and v36 reuse v34 notes. In v36 the examples change with the target. A no-note reference may include records. "
              "The comparisons are descriptive.", 9.5, SUBTLE)
        out.mkdir(parents=True, exist_ok=True)
        for ext in ("pdf", "png"):
            metadata = {"CreationDate": None, "ModDate": None} if ext == "pdf" else {}
            with (out/("reversals." + ext)).open("xb") as stream:
                fig.savefig(stream, format=ext, dpi=150, facecolor="white", metadata=metadata)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("releases", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.releases, args.report, args.output)
