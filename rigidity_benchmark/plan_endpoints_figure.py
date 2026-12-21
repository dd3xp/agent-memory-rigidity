"""Display exact sensitivity sets. These are finite completions, not sampling intervals."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .bank35_figure import INK, MUTED, RULE
from .pair36_switch import BATCHES
from .plan_endpoints import analyze
from .runner import load, save

MODES = ((0, "common", "v34   Shared records"), (1, "empty", "v35   No records"),
         (1, "masked", "v35   Orders masked"), (1, "full", "v35   Full records"),
         (2, "split", "v36   Paired examples"))
FREE, KEPT, DOT = "#91a7b4", "#006b68", "#b03e16"


def render(root, scores, out):
    import matplotlib as mpl
    from matplotlib.figure import Figure

    data = analyze(root)
    if load(scores) != data:
        raise ValueError("Unverified endpoint analysis")
    out.mkdir(parents=True, exist_ok=False)
    hashes = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "text.color": INK,
                         "pdf.fonttype": 42, "pdf.compression": 6, "text.usetex": False}):
        fig = Figure(figsize=(12, 6.6))
        fig.text(.045, .914, "Can missing submissions explain the delivery gap?", size=20, weight="bold")
        fig.text(.045, .850, "Outdated workflow minus no note, in percentage points. Each row holds the visible examples fixed.",
                 size=11, color=MUTED)
        ax = fig.add_axes([.29, .205, .55, .49])
        ax.set(xlim=(-54, 44), ylim=(-.53, 4.58))
        ax.axis("off")
        for i in (-50, -25, 0, 25, 40):
            ax.axvline(i, linewidth=1.2 if not i else .7, color=MUTED if not i else RULE)
            ax.text(i, -.78, f"{i:+d}" if i else "0", color=MUTED, size=10, ha="center")
        for i in range(4):
            ax.axhline(i+.5, xmin=-.45, xmax=1.19, clip_on=False, linewidth=.5, color=RULE)
        for i, (j, key, label) in enumerate(MODES):
            values = data["results"][BATCHES[j]]["modes"][key]["old_minus_no_note"]
            net, n = values["actual_net"], values["denominator"]
            y = 4 - i
            tr = ax.get_yaxis_transform()
            ax.text(-.445, y, label, transform=tr, size=11, weight="bold", va="center")
            ax.text(1.195, y, f"{net:+d} / {n}", transform=tr, ha="right", va="center", weight="bold", size=11)
            for name, color, dy in (("free_missing_nets", FREE, .135), ("keep_terminal_pair_nets", KEPT, -.135)):
                x = [100*a/n for a in values[name]]
                ax.scatter(x, [y+dy]*len(x), c=color, s=22, marker="s", zorder=2, linewidths=0)
            ax.scatter([100*net/n], [y+.135], c=DOT, s=75, edgecolor="white", linewidth=1.2, zorder=3)
        fig.text(.045, .745, "Evidence condition", color=MUTED, weight="bold", size=10)
        fig.text(.947, .745, "Observed net", color=MUTED, weight="bold", size=10, ha="right")
        for x, color, shape, text in ((.296, FREE, "s", "Any missing result"),
                                      (.503, KEPT, "s", "Keep final arguments"), (.722, DOT, "o", "Observed")):
            ax.scatter([x], [.751], c=color, s=46, marker=shape, transform=fig.transFigure, clip_on=False)
            fig.text(x+.015, .745, text, size=10, color=INK)
        fig.text(.045, .080, "Each square is one possible net. The circle replaces the square at the observed value. Actual submissions stay fixed.",
                 size=10, color=MUTED)
        fig.text(.045, .039, "Each scene shares one no-note decision across two outdated workflows. The sets describe missing data, not confidence intervals.",
                 size=10, color=MUTED)
        for fmt in ("png", "pdf"):
            target = out/f"endpoints.{fmt}"
            with target.open("xb") as f:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(f, format=fmt, dpi=140, facecolor="white", metadata=meta)
            hashes[target.name] = digest(target.read_bytes())
        fig.clear()
    save(out/"manifest.json", dict(source=digest(scores.read_bytes()), figures=hashes,
                                   matplotlib=mpl.__version__, dpi=140, model_calls=0))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("scores", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.root, args.scores, args.output)
