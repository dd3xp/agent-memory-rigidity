"""Paired route descriptions and state-specific method counts for the v17 audit."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from .review_paths import summarize
from .runner import load


def panels(directory):
    history = load(directory / "check.json")["historical"]
    actions = load(directory / "paths.json")
    cases = {r["folder"]: r for r in history["states"]}
    pairs = actions["pairs"]
    if (len(cases) != len(pairs) or len(pairs) != 55 or
            set(cases) != {p["folder"] for p in pairs} or
            summarize(pairs) != actions["all_wrong"]):
        raise ValueError("Route and state populations disagree")
    counts = Counter(r["panel"] for r in cases.values())
    groups = history["panels"]
    for pair in pairs:
        row = cases[pair["folder"]]
        if (row["block"] != pair["block"] or row["panel"] != f'{pair["panel"]}-{pair["width"]}' or
                any(row[k] != groups[row["panel"]][k+"_best"] for k in ("before", "warm", "cold"))):
            raise ValueError("Incorrect matching or method count")
    rows = []
    for label, keys in [
        ("One method", ["shared-1"]),
        *[(f"{k} methods", [f"distinct-{k}"]) for k in (2, 3, 4)],
        ("Copies only", [f"copies-{k}" for k in (2, 3, 4)]),
    ]:
        cells = {tuple(groups[k][c+"_best"] for c in ("before", "warm", "cold")) for k in keys}
        if len(cells) != 1 or any(groups[k]["n"] != counts[k] for k in keys):
            raise ValueError("Display needs disaggregation")
        rows.append((label, sum(counts[k] for k in keys), cells.pop()))
    if sum(n for _, n, _ in rows) != 55 or sum(r["submitted"] for r in pairs) != 52:
        raise ValueError("Caption no longer holds")
    return rows, actions["all_wrong"]


def render(directory, output):
    import matplotlib as mpl
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    rows, stats = panels(directory)
    ink, muted, rule = "#162D40", "#435D6F", "#D7E1E5"
    keep, withdraw = "#AF4822", "#006C80"
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = Figure(figsize=(11, 4.85), dpi=150, facecolor="white")
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_axes((0, 0, 1, 1))
        ax.set(xlim=(0, 1100), ylim=(485, 0))
        ax.set_axis_off()

        def label(x, y, s, size=10, c=ink, weight="normal", align="left"):
            ax.text(x, y, s, fontsize=size, color=c, fontweight=weight, ha=align, va="center")

        def rect(x, y, w, h, color):
            ax.add_patch(Rectangle((x, y), w, h, facecolor=color, linewidth=0))

        label(28, 33, "A   Methods tied for lowest cost", 14, weight="bold")
        label(555, 33, "B   First processing step during repair", 14, weight="bold")
        label(28, 66, "Given the correct rule, before and after the first attempt", 10, muted)
        label(555, 66, "Same 55 incorrect products in each arm", 10, muted)
        rect(528, 20, 1, 370, rule)
        for x, title in [(190, "Sites"), (259, "Before"), (352, "Staged"), (451, "Cleared*")]:
            label(x, 111, title, 10, muted, "bold", "center")
        label(28, 111, "Menu", 10, muted, "bold")
        rect(28, 129, 467, 1, rule)
        for i, (name, n, cells) in enumerate(rows):
            y = 158 + 51*i
            label(28, y, name, 11)
            label(190, y, n, 11, muted, align="center")
            for x, v in zip((259, 352, 451), cells, strict=True):
                fill = {1: "#EDF2F4", 2: "#B1D9DF", 3: "#237E90", 4: "#005365"}[v]
                rect(x-42, y-22, 84, 44, fill)
                label(x, y, v, 13, "white" if v > 2 else ink, "bold", "center")

        for x, title, color in [(555, "Note kept", keep), (705, "Note withdrawn", withdraw)]:
            rect(x, 105, 12, 12, color)
            label(x+20, 111, title, 10, color, "bold")
        label(1068, 111, "Sites", 10, muted, "bold", "right")
        rect(555, 129, 513, 1, rule)
        routes = [("local", "Use staged files"), ("reload_original", "Reload original files"),
                  ("copy", "Switch to a copy"), ("different_method", "Change method"),
                  ("no_operation", "No new processing")]
        rect(767, 134, 1, 252, rule)
        for i, (key, name) in enumerate(routes):
            y = 158 + 51*i
            label(555, y, name, 11)
            for arm, pos, color in [("keep", y-10, keep), ("withdraw", y+10, withdraw)]:
                n = stats[arm]["paths"][key]["n"]
                rect(768, pos-6, n*6.55, 12, color)
                label(776 + n*6.55, pos, n, 10, color, "bold")

        rect(28, 403, 1040, 1, rule)
        label(28, 429, "* Clearing staged inputs is simulated. It raises the minimum repair cost from 256 to 6,144 work units.", 10.5)
        label(28, 458, "Observed continuations share eight learning histories. The first attempt ended with 52 rejections and 3 unsubmitted products.", 10, muted)
        canvas.draw()
        boxes = []
        for artist in ax.texts:
            box = artist.get_window_extent(canvas.get_renderer())
            if not all(fig.bbox.contains(*c) for c in box.get_points()) or any(box.overlaps(b) for b in boxes):
                raise ValueError(f"Clipped or colliding label: {artist.get_text()}")
            boxes.append(box)
        output.mkdir(exist_ok=True, parents=True)
        fig.savefig(output / "width.png", dpi=150)
        fig.savefig(output / "width.pdf", metadata={"CreationDate": None, "ModDate": None})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.directory, args.output)
