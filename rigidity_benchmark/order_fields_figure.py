"""Draw discrete completion sets for eight separate, registered totals."""
from argparse import ArgumentParser
from pathlib import Path

from .order_fields import RELEASES
from .runner import load

QUESTIONS = ("Adding the old workflow", "Incompatible vs. matched notes",
             "Which field follows the writer?", "Efficient reuse and repair",
             "A note conflicts with a rejection", "Showing the last failed order",
             "Concealment × stale workflow", "Adding a workflow after rejection")
INK, MUTED = "#163046", "#48627a"
BLUE, ORANGE = "#246a93", "#af3b13"


def render(source, output):
    import matplotlib as mpl
    from matplotlib.figure import Figure

    studies = load(source)["studies"]
    output.mkdir(parents=True, exist_ok=True)
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42, "text.color": INK}):
        fig = Figure(figsize=(10.6, 5.85))
        fig.text(.03, .926, "What can the same recorded path tell us?", size=17, weight="bold")
        fig.text(.03, .867, "Keep the method, sites, step costs, status and delivery. Hide only the final rebuilt order.",
                 size=11, color=MUTED)
        ax = fig.add_axes((.40, .172, .43, .635))
        ax.set(xlim=(-34, 47), ylim=(-.55, 7.85))
        ax.set_axis_off()
        ax.text(-.86, 7.56, "Study and endpoint", transform=ax.get_yaxis_transform(),
                weight="bold", size=10.5, va="center")
        ax.text(1.30, 7.56, "Recorded", transform=ax.get_yaxis_transform(),
                weight="bold", size=10.5, ha="right", va="center")
        for x in (-30, -15, 0, 15, 30, 45):
            ax.plot([x, x], [-.42, 7.29], color=MUTED if x == 0 else "#d8e1e8", lw=.7)
            ax.text(x, 7.56, str(x).replace("-", "−"), va="center", ha="center",
                    size=9, color=MUTED)
        for i, (stem, label) in enumerate(zip(RELEASES, QUESTIONS, strict=True)):
            version, y = i + 26, 7-i
            row = studies[str(version)]
            values = row["support"]["none"]
            if row["study"] != f"release-v{version}-{stem}" or row["support"]["full"] != [row["net"]]:
                raise ValueError("Check release names and completion sets")
            if row["net"] not in values or sorted(set(values)) != values:
                raise ValueError("Missing or repeated completion")
            ax.text(-.86, y, f"v{version}", va="center", transform=ax.get_yaxis_transform(),
                    weight="bold", size=10.1, color=BLUE)
            ax.text(-.74, y, label, va="center", size=10.1, transform=ax.get_yaxis_transform())
            ax.scatter(values, [y]*len(values), s=8, color=BLUE, lw=0, zorder=3)
            ax.scatter(row["net"], y+.21, s=34, color=ORANGE, marker="v", lw=0, zorder=4)
            summary = f'{row["net"]:+d} / {row["denominator"]}'.replace("-", "−")
            ax.text(1.30, y, summary, va="center", ha="right", size=10.5, weight="bold", color=ORANGE,
                    transform=ax.get_yaxis_transform())
        ax.scatter(.044, .123, s=16, color=BLUE, transform=fig.transFigure, clip_on=False)
        fig.text(.062, .123, "Feasible signed numerator", size=10.2, va="center")
        ax.scatter(.355, .123, s=42, marker="v", color=ORANGE, transform=fig.transFigure, clip_on=False)
        fig.text(.373, .123, "Observed numerator", size=10.2, va="center")
        fig.text(.626, .123, "v29 has a single feasible total.", size=10.2, va="center", color=MUTED)
        fig.text(.03, .047, "Points enumerate compatible logs. Each row has its own contrast, denominator and randomization test.",
                 size=10, color=MUTED)
        for fmt in ("png", "pdf"):
            with (output/("order-fields."+fmt)).open("xb") as file:
                metadata = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(file, format=fmt, facecolor="white", dpi=150, metadata=metadata)
        fig.clear()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
