"""Visualize observed and fixed-policy counterfactual deliveries separately."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .competing_design import STUDY, VIEWS
from .competing_figure import TITLES
from .post_catalog_figure import GRAY, INK, LINE, DPI
from .release_equivalence import CASES
from .runner import load, save

GREEN = "#0C6856"
PALE = "#D0ECE4"
AMBER = "#8D421A"
TERMS = ("Strict", "West equivalent", "East equivalent", "Both equivalent")


def checked(source):
    data = load(source/"exploration/file-equivalence.json")
    scores = load(source/"analysis/scores.json")["scenes"]
    n = len(scores)
    if not n or data["scenes"] != n or data["model_calls"] or data["fixed_batches"] != 5*n:
        raise ValueError("Expected observed five-way decisions and zero new calls")
    totals = {}
    for mask, case in enumerate(CASES):
        counts = {}
        for arm in VIEWS:
            labels = [s[arm]["product"] for s in scores]
            win = labels.count("accepted")
            extra = sum(labels.count(k) for i, k in enumerate(("west", "east", "both"), 1)
                        if (i & ~mask) == 0)
            cell = data["summary"][case]["views"][arm]
            if (cell["delivered"] != win+extra or cell["rescued"] != extra
                    or cell["unpublished"] != labels.count("no_product")):
                raise ValueError("Physical replay and submitted products disagree")
            counts[arm] = win, extra
        totals[case] = counts
    return n, totals


def draw(n, totals):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(14, 8), dpi=DPI, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def text(x, y, msg, size=11, color=INK, bold=False, align="left"):
        ax.text(x, y, str(msg), va="center", ha=align, weight="bold" if bold else "normal",
                color=color, fontsize=size)

    def bar(x, y, width, height, color):
        ax.add_patch(Rectangle((x, y-height/2), width, height, lw=0, facecolor=color))

    text(.04, .94, "Same commands, different chances of delivery", 21, bold=True)
    text(.96, .94, f"{5*n} fixed decisions   /   no new calls", 11, GRAY, align="right")
    ax.plot([.04, .96], [.895, .895], color=LINE)
    text(.04, .843, "Observed", 12, GREEN, True)
    text(.212, .843, "Offline replay on reordered records", 12, AMBER, True)
    text(.96, .843, "Each column keeps all decisions, including non-submissions.", 10, GRAY, align="right")
    ax.plot([.198, .198], [.873, .16], color=LINE)
    for i, (case, title) in enumerate(zip(CASES, TERMS, strict=True)):
        x = .035+.172*i
        width = .132
        middle = x+width/2
        text(middle, .757, title, 12, INK, True, "center")
        valid = 1 << i.bit_count()
        text(middle, .709, f"{valid} of 4 recipes valid", 10, GRAY, align="center")
        # Each binary pair denotes deviation from the current target.
        for bits in range(4):
            ok = (bits & ~i) == 0
            bx = middle-.016+.032*(bits & 1)
            by = .648-.047*(bits >> 1)
            bar(bx-.0145, by, .029, .041, GREEN if ok else "#EAF0F3")
            text(bx, by, ("OK", "W", "E", "EW")[bits], 8,
                 "white" if ok else GRAY, bold=True, align="center")
        for j, arm in enumerate(VIEWS):
            y = .515-.076*j
            win, more = totals[case][arm]
            bar(x, y, width, .045, "#F0F4F6")
            bar(x, y, width*win/n, .045, GREEN)
            if more:
                bar(x+width*win/n, y, width*more/n, .045, PALE)
            text(x+width+.009, y, win+more, 11, bold=True)
    text(.759, .755, "Green squares pass", 12, INK, True)
    for j, label in enumerate(("OK   Matches target", "W     West only", "E      East only", "EW   Both streams")):
        text(.759, .704-.038*j, label, 10, GRAY)
    for j, title in enumerate(TITLES):
        text(.759, .515-.076*j, title+f"  /  {n}", 11, INK, True)
    ax.plot([.04, .96], [.154, .154], color=LINE)
    for x, color, label in ((.04, GREEN, "Already correct"), (.251, PALE, "Newly accepted at the same cost"),
                            (.598, "#F0F4F6", "Still unsuccessful")):
        bar(x, .108, .018, .023, color)
        text(x+.026, .108, label, 10, GRAY)
    text(.04, .05, "The two middle columns have the same number of valid recipes. Which stream tolerates an outdated order changes the result.", 11)
    return fig


def render(source, output):
    import matplotlib as mpl

    n, totals = checked(source)
    output.mkdir(parents=True, exist_ok=True)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = draw(n, totals)
        fig.canvas.draw()
        boxes = []
        for text in fig.axes[0].texts:
            box = text.get_window_extent(fig.canvas.get_renderer())
            if (not fig.bbox.contains(box.x0, box.y0) or not fig.bbox.contains(box.x1, box.y1)
                    or any(box.overlaps(previous) for previous in boxes)):
                raise ValueError("Clipped or overlapping text at "+text.get_text())
            boxes.append(box)
        for fmt in ("png", "pdf"):
            path = output/("equivalence."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    sources = ("exploration/file-equivalence.json", "analysis/scores.json")
    save(output/"equivalence.json", dict(study=STUDY, files=files, raster_dpi=DPI, inches=[14, 8],
         sources={n: digest((source/n).read_bytes()) for n in sources}, matplotlib=mpl.__version__))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
