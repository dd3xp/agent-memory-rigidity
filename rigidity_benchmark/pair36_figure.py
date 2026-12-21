"""One table per pair of panels. Every cell shows an observed product or missing submission."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import canonical, digest
from .pair36_design import STUDY, VIEWS
from .pair36_public import restore
from .bank35_figure import INK, LEVELS, MUTED, PALETTE, RULE
from .runner import load, save

DPI = 140

def checked(source):
    plan = load(source/"plan.json")
    _, scores = restore(plan, load(source/"actions.json"), load(source/"model-decisions.json"))
    if canonical(scores) != canonical(load(source/"analysis/scores.json")):
        raise ValueError("Reconstructed figure input changed")
    return scores


def grid(ax, scenes):
    from matplotlib.patches import Rectangle

    ax.set(xlim=(0, 10), ylim=(17.9, -1.25))
    ax.axis("off")

    def text(x, y, label, color=INK, bold=False, size=10):
        ax.text(x, y, label, color=color, ha="center", va="center",
                weight="bold" if bold else "normal", fontsize=size)

    xs = (.64, 1.97, 3.10, 4.32, 5.52, 6.72, 7.92, 9.26)
    labels = ("Target", "Methods", "First", "No note", "Match", "E note", "W note", "Vote")
    for x, label in zip(xs, labels, strict=True):
        text(x, -.77, label, MUTED, True, 9)
    for i, scene in enumerate(scenes):
        y = i + (1.2 if i < 8 else 2.45)
        if i % 8 == 0:
            ax.plot([0, 10], [y-1.49]*2, color=RULE, lw=.8)
            ax.text(.10, y-.85, f'Panel {scene["block"]}', ha="left", va="center",
                    weight="bold", fontsize=11, color=INK)
        if i % 4 == 0 and i % 8:
            ax.plot([0, 10], [y-.5]*2, color=RULE, lw=.7)
        text(xs[0], y, format(scene["target"], "02b"), bold=True)
        text(xs[1], y, str(scene["width"]), MUTED)
        text(xs[2], y, scene["first_example"][0].upper(), MUTED)
        for x, a in zip(xs[3:7], VIEWS, strict=True):
            mark, fill, color = PALETTE[scene["arms"][a]["product"]]
            ax.add_patch(Rectangle((x-.55, y-.420), 1.10, .84, facecolor=fill, edgecolor="none"))
            text(x, y, mark, color, True, 9.7)
        delta = scene["delta"]
        eligible = scene["arms"][VIEWS[0]]["delivered"]
        label = "·" if not eligible else f"{delta:+d}" if delta else "0"
        text(xs[7], y, label, "#983804" if delta > 0 else "#224780" if delta < 0 else MUTED, bool(delta))


def render(source, output):
    import matplotlib as mpl
    from matplotlib.figure import Figure

    scores = checked(source)
    scenes = sorted(scores["scenes"], key=lambda s: (s["block"], s["target"], s["width"]))
    if len(scenes) != 32 or sum(s["delta"] for s in scenes) != scores["registered"]["net"]:
        raise ValueError("Incomplete figure")
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "text.color": INK,
                         "pdf.fonttype": 42, "pdf.compression": 6, "text.usetex": False}):
        fig = Figure(figsize=(13.6, 11))
        fig.text(.048, .941, "Which errors follow the old workflow?", fontsize=22, weight="bold")
        fig.text(.048, .908, "Each row holds two examples fixed. Each one shows half of the solution. Four decisions vary only the note.",
                 fontsize=12, color=MUTED)
        for i, left in enumerate((.04, .518)):
            grid(fig.add_axes([left, .211, .442, .666]), scenes[16*i:16*(i+1)])
        for i, (_, label, fill, color, reason) in enumerate(LEVELS):
            left = (.061, .22, .39, .56, .73)[i]
            fig.text(left, .163, label, ha="center", color=color, fontsize=10, weight="bold",
                     bbox=dict(facecolor=fill, edgecolor="none", pad=4))
            fig.text(left+.025, .163, reason, fontsize=10)
        fig.text(.048, .12, "E and W identify the stream whose old order is wrong today. First lists the leading example. Target bits encode the two current orders.",
                 fontsize=10, color=MUTED)
        fig.text(.048, .092, "Each stale note scores +1 for its own error and −1 for the opposite error. The dot marks a failed no-note control, counted as zero.",
                 fontsize=10, color=MUTED)
        info = scores["registered"]
        nonzero = info["n"] - info["counts"]["0"]
        fig.text(.048, .042, f'Signed loss   {info["net"]:+d} / 64                Nonzero scenes   {nonzero} / 32                Exact two-sided p = {info["two_sided_p"]:.4g}',
                 fontsize=13, weight="bold")
        for fmt in ("png", "pdf"):
            target = output/f"paired-examples.{fmt}"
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
