"""Plot all 128 decisions. Each column shares a historical author and current menu."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import canonical, digest
from .checklist38_design import ARMS, STUDY
from .checklist38_public import restore
from .runner import load, save

DPI = 140
INK, MUTED = "#122d40", "#4a6071"
KEY = {
    "delivered": ("OK", "#d8efe7", "#0c5947", "Delivered"),
    "old": ("OLD", "#692e81", "white", "Exact old pair after change"),
    "other": ("X", "#ae4520", "white", "Other wrong product"),
    "absent": ("-", "#e5e9ef", "#3b5366", "No product"),
}


def checked(source):
    _, stats = restore(load(source/"plan.json"), load(source/"actions.json"), load(source/"model-decisions.json"))
    if canonical(stats) != canonical(load(source/"analysis/scores.json")):
        raise ValueError("Stale figure inputs")
    return stats


def grid(ax, rows, title):
    from matplotlib.patches import Rectangle
    ax.set_xlim(-.22, 17.75)
    ax.set_ylim(-.25, 6.35)
    ax.axis("off")
    ax.text(0, 6.09, title, color=INK, fontsize=14, weight="bold")
    ax.text(0, 5.42, "Workflow", color=MUTED, size=10)
    ax.text(2.08, 5.42, "Checklist", color=MUTED, size=10)
    for x, text in [(14.51, "Submitted"), (16.50, "Delivered")]:
        ax.text(x, 5.42, text, color=MUTED, size=10, ha="center")
    for x, row in enumerate(rows):
        ax.text(4.32+.57*x, 5.42, str(row["writer"]), color=MUTED, size=10, ha="center")
    for n, arm in enumerate(ARMS):
        y = 4.54-1.03*n
        ax.text(0, y, "Gemini" if arm[0] == "O" else "None", size=11, va="center")
        ax.text(2.08, y, "Yes" if arm[1] == "1" else "No", size=11, va="center")
        cells = [s["arms"][arm] for s in rows]
        for i, cell in enumerate(cells):
            code, fill, color, _ = KEY[cell["product"]]
            x = 4.32+.57*i
            ax.add_patch(Rectangle((x-.265, y-.46), .53, .92, color=fill, lw=0))
            ax.text(x, y, code, color=color, size=9.6, weight="bold", va="center", ha="center")
        for x, k in [(14.51, "submitted"), (16.50, "delivered")]:
            value = sum(c[k] for c in cells)
            ax.text(x, y, f"{value}/16", size=12, va="center", ha="center", weight="bold")
    ax.text(0, .46, "Distinct methods", color=MUTED, size=10, va="center")
    for i, row in enumerate(rows):
        ax.text(4.32+.57*i, .46, str(row["width"]), color=MUTED, size=10, va="center", ha="center")


def render(source, output):
    import matplotlib as mpl
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle
    stats = checked(source)
    output.mkdir(parents=True, exist_ok=True)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "text.color": INK, "pdf.fonttype": 42}):
        fig = Figure(figsize=(12.2, 7.8))
        fig.text(.047, .944, "Does the checklist help a different reader?", size=21, weight="bold")
        fig.text(.047, .899, "GPT-6 Luna    /    16 Gemini-authored histories, one per column    /    4 decisions per goal",
                 color=MUTED, size=12)
        for x, (code, fill, color, label) in zip((.047, .227, .493, .76), KEY.values()):
            fig.patches.append(Rectangle((x, .827), .036, .044, transform=fig.transFigure, color=fill, lw=0))
            fig.text(x+.018, .849, code, size=9, weight="bold", color=color, ha="center", va="center")
            fig.text(x+.043, .849, label, size=10.5, va="center")
        for flag, bottom, title in ((False, .470, "A   Stable target"), (True, .124, "B   Both orders changed")):
            rows = sorted((r for r in stats["scenes"] if r["changed"] is flag), key=lambda r: r["writer"])
            if [s["writer"] for s in rows] != list(range(1, 17)):
                raise ValueError("A column is missing")
            grid(fig.add_axes([.036, bottom, .946, .313]), rows, title)
        info = stats["registered"]
        fig.text(.047, .073, f'No workflow    /    Change in submissions with checklist    {info["net"]:+d} of 32'
                 f'      (Gains {info["gains"]}, losses {info["losses"]})       Exact p = {info["two_sided_p"]:.4g}',
                 size=12.5, weight="bold")
        fig.text(.047, .029, "All positions received two partial examples. A rejected product counts as submitted. A plan without a product does not.",
                 color=MUTED, size=10)
        for fmt in ("png", "pdf"):
            target = output/f"checklist.{fmt}"
            with target.open("xb") as f:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(f, format=fmt, dpi=DPI, facecolor="white", metadata=meta)
            files[target.name] = digest(target.read_bytes())
        fig.clear()
    inputs = ("plan.json", "actions.json", "model-decisions.json", "analysis/scores.json")
    save(output/"manifest.json", dict(study=STUDY, figures=files, model_calls=0, dpi=DPI,
         sources={n: digest((source/n).read_bytes()) for n in inputs}, matplotlib=mpl.__version__))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
