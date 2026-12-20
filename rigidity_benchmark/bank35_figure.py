"""The 192 assigned positions ordered by panel, menu width and contract."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import canonical, digest
from .bank35_design import STUDY, VIEWS
from .bank35_public import restore
from .bank_exposure import MODES
from .runner import load, save

INK, MUTED, RULE = "#142e40", "#445965", "#c9d4db"
LEVELS = (("accepted", "OK", "#e1f1ea", "#135945", "Delivered"),
          ("east", "E", "#ac401b", "white", "East wrong"),
          ("west", "W", "#305794", "white", "West wrong"),
          ("both", "EW", "#654983", "white", "Both wrong"),
          ("no_product", "–", "#e3e5e9", "#384959", "No product"))
PALETTE = {k: (code, fill, color) for k, code, fill, color, _ in LEVELS}
GROUPS = ("No note", "Matching note", "East stale", "West stale")
DPI = 140


def checked(source):
    plan = load(source/"plan.json")
    _, scores = restore(plan, load(source/"actions.json"), load(source/"model-decisions.json"))
    if canonical(scores) != canonical(load(source/"analysis/scores.json")):
        raise ValueError("Reconstructed figure input changed")
    return scores


def grid(ax, scores):
    from matplotlib.patches import Rectangle

    ax.set(xlim=(0, 17), ylim=(19.7, -2.1))
    ax.axis("off")

    def label(x, y, text, *, bold=False, color=INK, size=11):
        ax.text(x, y, str(text), color=color, va="center", ha="center",
                fontsize=size, weight="bold" if bold else "normal")

    for x, name in ((.42, "Files"), (1.46, "Methods"), (2.58, "Target")):
        label(x, -.58, name, color=MUTED, size=10)
    ordered = sorted(scores["scenes"], key=lambda s: (s["block"], s["width"], s["target"]))
    for i, scene in enumerate(ordered):
        y = .5+i
        if i % 4 == 0:
            label(.42, y+1.5, chr(64+scene["block"]), bold=True, size=14)
            ax.plot([0, 16.95], [i, i], color=RULE, lw=.9)
        if i % 2 == 0:
            label(1.46, y+.5, scene["width"], bold=True)
        label(2.58, y, format(scene["target"], "02b"), color=MUTED)
    ax.plot([0, 16.95], [16, 16], color=RULE, lw=.9)
    label(1.55, 16.63, "Delivered / 16", bold=True)
    for j, (arm, title) in enumerate(zip(VIEWS, GROUPS, strict=True)):
        center = 4.85+3.49*j
        label(center, -1.55, title, bold=True, size=13)
        for h, mode in enumerate(MODES):
            x = center + 1.035*(h-1)
            label(x, -.58, ("None", "Masked", "Full")[h], color=MUTED, size=10)
            for i, scene in enumerate(ordered):
                code, fill, color = PALETTE[scene["arms"][arm][mode]["product"]]
                ax.add_patch(Rectangle((x-.47, i+.058), .94, .884, color=fill, lw=0))
                label(x, i+.5, code, bold=True, color=color, size=10)
            label(x, 16.63, scores["counts"][arm][mode].get("accepted", 0), bold=True, size=13)
    for x, (_, code, fill, color, meaning) in zip((0, 3.22, 6.66, 10.06, 13.54), LEVELS, strict=True):
        ax.add_patch(Rectangle((x, 17.63), .74, .77, color=fill, lw=0))
        label(x+.37, 18, code, color=color, size=10, bold=True)
        ax.text(x+.9, 18, meaning, va="center", fontsize=11)


def render(source, output):
    import matplotlib as mpl
    from matplotlib.figure import Figure

    scores = checked(source)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "text.color": INK,
                         "pdf.fonttype": 42, "pdf.compression": 6, "text.usetex": False}):
        fig = Figure(figsize=(13.5, 11.4))
        fig.text(.05, .946, "Can worked examples prevent an outdated workflow error?", fontsize=21, weight="bold")
        fig.text(.05, .91, "Each row fixes the files, available methods and current target. Each triplet varies only the records shown with a fixed note condition.",
                 fontsize=11.8, color=MUTED)
        grid(fig.add_axes([.05, .118, .904, .774]), scores)
        info = scores["registered"]["primary"]["test"]
        fig.text(.05, .122, "None hides the records. Masked hides the old order arguments. Full shows all eight records. Each cell represents a separate decision.",
                 fontsize=11, color=MUTED)
        fig.text(.05, .092, "Target bits refer to East and West. The menus change the number of distinct methods. Each menu has eight shortest routes.",
                 fontsize=11, color=MUTED)
        fig.text(.05, .045, f'Signed recovery, full vs none    {info["net"]:+d} / 32             Informative pairs    {info["informative"]} / 32             Exact two-sided p = {info["two_sided_p"]:.4g}',
                 fontsize=12, weight="bold")
        for fmt in ("png", "pdf"):
            target = output/f"records.{fmt}"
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
