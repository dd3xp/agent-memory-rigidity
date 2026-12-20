"""Render the complete study grid with a separate signed-loss row per panel."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import canonical, digest
from .common34_design import STUDY, VIEWS
from .common34_layers import stratify
from .common34_public import details, restore
from .runner import load, save


INK, MUTED, RULE = "#112f42", "#4b6072", "#dae1e8"
GREEN, BRICK, BLUE = "#076653", "#ac401b", "#305794"
LEGEND = (("OK", GREEN, "delivered"), ("E", BRICK, "East wrong"),
          ("W", BLUE, "West wrong"), ("EW", "#694e83", "both wrong"),
          ("–", MUTED, "no product"))
CODES = dict(zip(("accepted", "east", "west", "both", "no_product"), LEGEND, strict=True))
ROWS = ("Records only", "+ Matched", "+ East stale", "+ West stale")
DPI = 140


def checked(source):
    plan = load(source/"plan.json")
    ledger = load(source/"model-decisions.json")
    acts = load(source/"actions.json")
    rows, scores, _ = restore(plan, acts, ledger)
    items = list(details(plan, rows, ledger, acts["pipe_required"]))
    layers = stratify(items, scores, rows)
    if (canonical(scores) != canonical(load(source/"analysis/scores.json"))
            or canonical(layers) != canonical(load(source/"analysis/strata.json"))):
        raise ValueError("Unconfirmed inputs")
    return plan, scores, layers


def draw_panel(ax, panel, scores, layers):
    from matplotlib.patches import Rectangle

    ax.set(xlim=(-3, 8.7), ylim=(5.1, -2.45))
    ax.axis("off")
    block = panel["owner"]
    scenes = [s for s in scores["scenes"] if s["block"] == block]
    ax.text(-3, -1.98, f"File set {block}", fontsize=13, weight="bold", va="center")
    if not scenes:
        ax.text(1.8, 1.55, "Not eligible for transfer", color=MUTED, ha="center")
        return
    info = layers["by_panel"][str(block)]
    ax.text(8.45, -1.98, f'Signed loss   {info["numerator"]:+d} / {info["denominator"]}',
            fontsize=11, color=MUTED, ha="right", va="center")
    ax.plot([-3, 8.45], [-1.55, -1.55], color=RULE, lw=1.0)
    ax.text(-3, -.89, "Target", color=MUTED, va="center", fontsize=10)
    for k, target in enumerate(panel["edge"]):
        ax.text(1.5+4.7*k, -.89, f"{target:02b}", fontsize=11.5, weight="bold", ha="center", va="center")
    ax.text(-3, -.08, "Methods", color=MUTED, fontsize=10, va="center")
    for i, label in enumerate(ROWS):
        ax.text(-3, .77+i*.9, label, fontsize=10.5, va="center")
    ax.text(-3, 4.43, "Contribution", fontsize=10.5, weight="bold", va="center")
    for s in scenes:
        x = s["width"]-1+4.7*panel["edge"].index(s["target"])
        ax.text(x, -.08, str(s["width"]), color=MUTED, fontsize=10, ha="center", va="center")
        for i, arm in enumerate(VIEWS):
            value = s[arm]["product"]
            text, color, _ = CODES[value]
            y = .77+i*.9
            credited = i >= 2 and s[VIEWS[0]]["delivered"] and value in VIEWS[2:]
            ax.add_patch(Rectangle((x-.464, y-.406), .928, .812, lw=0, color=color, alpha=1 if credited else .115))
            ax.text(x, y, text, weight="bold", fontsize=10, va="center", ha="center",
                    color="white" if credited else color)
        delta = s["delta"]
        ax.text(x, 4.43, f"{delta:+d}" if delta else "0", ha="center", va="center",
                fontsize=11, color=INK if delta else MUTED, weight="bold" if delta else "normal")


def render(source, output):
    import matplotlib as mpl
    from matplotlib.figure import Figure

    plan, scores, layers = checked(source)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "text.color": INK,
                         "pdf.fonttype": 42, "pdf.compression": 6, "text.usetex": False}):
        fig = Figure(figsize=(14, 10.5))
        fig.text(.048, .937, "Which side fails when the workflow changes?", fontsize=21, weight="bold")
        fig.text(.048, .899, "Each column holds the target, workspaces and eight historical records fixed. Each row is a fresh decision.",
                 fontsize=12, color=MUTED)
        for x, (code, color, label) in zip((.048, .207, .393, .582, .778), LEGEND, strict=True):
            fig.text(x, .851, code, fontsize=12, color=color, weight="bold")
            fig.text(x+.032, .851, label, fontsize=11, color=INK)
        for i, panel in enumerate(plan["schedule"]):
            box = (.048+.475*(i % 2), .508-.323*(i//2), .43, .294)
            draw_panel(fig.add_axes(box), panel, scores, layers)
        fig.text(.048, .139, "Dark cells count only where records alone delivered. A loss on the supplied stale side adds 1. A loss on the opposite side subtracts 1.",
                 fontsize=10.8)
        fig.text(.048, .109, "Target bits give East and West order. 0 means replay then select. 1 means select then replay. All menus have eight shortest paths.",
                 fontsize=10.8, color=MUTED)
        c = layers["total"]
        p = scores["registered"]["two_sided_p"]
        if p is not None:
            fig.text(.048, .05, f'Own side   {c["own"]}           Opposite side   {c["other"]}           Signed loss   {c["numerator"]:+d} / {c["denominator"]}'
                     f'           Informative columns   {c["nonzero"]} / {c["scenes"]}           Two-sided p = {p:.5g}',
                     fontsize=11.5, weight="bold")
        for fmt in ("png", "pdf"):
            target = output/f"workflow-grid.{fmt}"
            with target.open("xb") as f:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(f, format=fmt, dpi=DPI, facecolor="white", metadata=meta)
            files[target.name] = digest(target.read_bytes())
        fig.clear()
    inputs = ("plan.json", "actions.json", "model-decisions.json", "analysis/scores.json", "analysis/strata.json")
    save(output/"manifest.json", dict(study=STUDY, figures=files, model_calls=0, dpi=DPI,
         sources={n: digest((source/n).read_bytes()) for n in inputs}, matplotlib=mpl.__version__))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
