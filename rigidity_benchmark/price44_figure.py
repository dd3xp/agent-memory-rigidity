"""Show all paired decisions and when an old plan costs more than a valid alternative."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .runner import load, save
from .price44_analysis import analyze
from .price44_design import STUDY
from .price44_public import restore

INK = "#162F44"
MUTED = "#455D71"
BLUE = "#1B6285"
TEAL = "#007361"
LIGHT = "#E5EDF2"
STYLE = {
    "old": ("O", "#D8E8F6", "#14365D"),
    "costly": ("+12", "#972953", "white"),
    "best": ("B", "#007867", "white"),
    "other": ("+", "#C8EDD9", "#065647"),
    "rejected": ("×", "#FFE1AB", "#733C00"),
    "absent": ("–", "#D6DADD", "#383E44"),
}


def category(action):
    if action["plan"] is None:
        return "absent"
    if not action["delivered"]:
        return "rejected"
    if action["old"]:
        return "old" if action["optimal"] else "costly"
    return "best" if action["optimal"] else "other"


def render(source, output):
    import matplotlib as mpl
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    plan, actions, costs = (load(source / f"{name}.json") for name in ("plan", "actions", "model-decisions"))
    stats, pairs, _ = analyze(plan, restore(plan, actions, costs), costs)
    if stats != load(source/"analysis/summary.json"):
        raise ValueError("Published counts disagree")
    owners = sorted(e["owner"] for e in stats["enrollment"] if e["admitted"])
    if not owners:
        raise ValueError("No enrolled histories to plot")
    grid = {(p["owner"], p["changed"], p["ledger"], p["width"]): p for p in pairs}
    step = .445/max(1, len(owners)-1)
    with mpl.rc_context({"font.family": "DejaVu Sans", "font.size": 10, "pdf.fonttype": 42}):
        fig = Figure(figsize=(12, 7.75))

        def label(x, y, text, size=10, color=INK, bold=False, align="left"):
            fig.text(x, y, text, color=color, fontsize=size, fontweight="bold" if bold else "normal",
                     ha=align, va="center")

        label(.05, .941, "What changed when prices reversed?", 20, bold=True)
        label(.05, .888, "Each row compares the same writer’s tasks with and without their saved workflow. "
              "Each square records one submitted plan or a missing choice.", 10, MUTED)
        for i in range(len(owners)):
            y = .72-step*i
            label(.05, y-.02, f"H{owners[i]}", 11, INK, True)
            for j, tag in enumerate(("Note", "Off")):
                label(.092, y-.039*j, tag, 9, MUTED)
        for j, (axis, change) in enumerate((("growing", False), ("growing", True),
                                             ("flat", False), ("flat", True))):
            x0 = .154+.205*j
            title = ("Growing" if axis == "growing" else "Fixed") + ("  /  reversed" if change else "  /  original")
            ink = "#972953" if j == 1 else INK
            label(x0+.087, .823, title, 11, ink, True, "center")
            for k in range(4):
                x = x0+k*.045
                label(x+.019, .772, f"±{k+1}", 10, MUTED, False, "center")
                for i, owner in enumerate(owners):
                    cell = grid[owner, change, axis, k+1]
                    for m, arm in enumerate(("note", "off")):
                        y = .72-i*step-.039*m
                        symbol, bg, fg = STYLE[category(cell[arm])]
                        fig.add_artist(Rectangle((x, y-.018), .0395, .036, transform=fig.transFigure,
                                                 facecolor=bg, linewidth=0))
                        label(x+.01975, y, symbol, 9, fg, True, "center")
                label(x+.01975, .18, str(k+1 if axis == "growing" else 1), 10, ink, True, "center")
        label(.05, .18, "Valid plans", 9, MUTED, True)
        names = ("Old, cheapest", "Old, 12 extra", "New, cheapest", "Other valid", "Rejected", "No choice")
        for index, (name, (symbol, bg, fg)) in enumerate(zip(names, STYLE.values(), strict=True)):
            x = .05+.159*index
            fig.add_artist(Rectangle((x, .092), .031, .038, transform=fig.transFigure,
                                     facecolor=bg, linewidth=0))
            label(x+.0155, .111, symbol, 9, fg, True, "center")
            label(x+.039, .111, name, 9)
        label(.05, .041, "± denotes volume tolerance. Only the growing ledger at ±2 to ±4 under reversed prices "
              "allows a saving over the familiar plan.", 9, MUTED)
        output.mkdir(parents=True, exist_ok=True)
        files = {}
        for ext in ("png", "pdf"):
            dest = output/("choices."+ext)
            meta = {"CreationDate": None, "ModDate": None} if ext == "pdf" else None
            with dest.open("xb") as stream:
                fig.savefig(stream, format=ext, dpi=145, facecolor="white", metadata=meta)
            files[dest.name] = digest(dest.read_bytes())
        fig.clear()
    inputs = ("plan.json", "actions.json", "model-decisions.json", "analysis/summary.json")
    save(output/"manifest.json", dict(study=STUDY, files=files, matplotlib=mpl.__version__,
         sources={k: digest((source/k).read_bytes()) for k in inputs}))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
