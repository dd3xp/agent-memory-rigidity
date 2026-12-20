"""One column per new state, with a separate tile for each exposure. Offline."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .post_catalog_figure import BLUE, GRAY, INK, LINE, ORANGE, DPI
from .availability_design import ARMS, STUDY, GOALS
from .availability_public import restore, details, width_rates
from .availability_score import label
from .runner import load, save


KEY = {"P": ("Publish directly", "#146856"), "S": ("Rebuild correctly", "#1E618F"),
       "D": ("Send old", "#AC371E"), "X": ("Rebuild old", "#843B70"),
       "E": ("Send empty", "#735132"), "M": ("Other error", "#4E5762"),
       "O": ("No submission", "#DEE4E9")}
LABELS = ("F   Available", "F   Expired", "W  Available", "W  Expired")
LETTERS = dict(direct_success="P", rebuilt_success="S", direct_rejected="D", rebuilt_old="X",
               direct_empty="E", other_wrong="M", no_submission="O")


def checked(source):
    plan = load(source/"plan.json")
    facts = load(source/"actions.json")
    ledger = load(source/"model-decisions.json")
    rows, scores, _ = restore(plan, facts, ledger)
    fit = width_rates(list(details(plan, rows)))
    if scores != load(source/"analysis/scores.json") or fit != load(source/"analysis/widths.json"):
        raise ValueError("Scores or width summaries differ")
    owners = {g["name"]: g for g in plan["schedule"]}
    grid = {}
    for row in rows:
        g = owners[row["group"]]
        grid.setdefault((g["owner"], g["width"], row["goal"]), {})[row["arm"]] = label(row)
    if any(set(v) != set(ARMS) for v in grid.values()):
        raise ValueError("Incomplete cell")
    if len(grid) != scores["eligible"]*9:
        raise ValueError("Unbalanced grid")
    return facts["enrolled"], grid, scores["registered"]


def draw(enrolled, grid, score):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(15, 11.8), dpi=DPI, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def text(x, y, msg, size=10, color=INK, bold=False, align="left"):
        ax.text(x, y, str(msg), va="center", ha=align, weight="bold" if bold else "normal",
                color=color, fontsize=size)

    def rect(x, y, width, height, color):
        ax.add_patch(Rectangle((x, y-height/2), width, height, facecolor=color, edgecolor="none"))

    text(.034, .955, "Does expiration help the agent correct a failed check?", 19, bold=True)
    text(.965, .955, "Gemini 3.5 Flash-Lite    /    V24", 10.5, GRAY, align="right")
    text(.034, .912, "F sees historical facts. W also sees its own workflow. Within each history, a column holds the same goal, menu and checked recipe.", 11.1)
    text(.034, .881, "Columns 1 to 4 count available methods. A dash marks the one unassigned menu size. All four decisions start with 16 actions left.", 11.1)
    for j, (letter, (name, color)) in enumerate(KEY.items()):
        x = (.034, .19, .35, .467, .59, .71, .835)[j]
        rect(x, .84, .018, .022, color)
        text(x+.009, .84, letter, 9, INK if letter == "O" else "white", True, "center")
        text(x+.023, .84, name, 9.7)
    rect(.034, .811, .931, .0015, LINE)
    text(.034, .784, "History", 10, bold=True)
    text(.115, .784, "Start", 10, bold=True)
    x0, step = .233, .208
    for j, title in enumerate(("Stable", "East changed", "West changed")):
        x = x0+j*step
        text(x+.087, .784, title, 11.5, bold=True, align="center")
        for k in range(4):
            text(x+.021+.044*k, .759, k+1, 9.5, GRAY, align="center")
    text(.91, .784, "Changed", 10, bold=True, align="center")
    text(.91, .759, "delivered / 6", 9.5, GRAY, align="center")
    for i, owner in enumerate(enrolled):
        h = owner["owner"]
        y = .706 - i*.077
        text(.034, y, f"H{h}", 11, bold=True)
        if not owner["staged"]:
            text(.115, y, "No qualifying old success and workflow", color=GRAY)
        else:
            for a, arm in enumerate(ARMS):
                pos = y + (1.5-a)*.017
                text(.115, pos, LABELS[a], 9.2, GRAY)
                n = 0
                for j, goal in enumerate(GOALS):
                    for k in range(4):
                        x = x0 + step*j + .044*k
                        if (h, k+1, goal) not in grid:
                            text(x+.021, pos, "-", 8.5, GRAY, align="center")
                            continue
                        result = grid[h, k+1, goal][arm]
                        n += int(goal != "neither" and result["delivered"])
                        letter = LETTERS[result["route"]]
                        rect(x, pos, .042, .015, KEY[letter][1])
                        text(x+.021, pos, letter, 8.3, INK if letter == "O" else "white", True, "center")
                text(.91, pos, n, 9.2, bold=True, align="center")
        rect(.034, y-.0385, .931, .001, LINE)
    text(.034, .095, "W delivery on changed targets", 12, bold=True)
    text(.41, .095, f'{score["n"]} matched decisions', 11)
    prob = score["two_sided_p"]
    text(.965, .095, "Exact two-sided p = " + ("undefined" if prob is None else f"{prob:.4g}"),
         11, GRAY, align="right")
    text(.034, .049, f'Only expired   {score["expired_only"]}', 12.5, BLUE, True)
    text(.28, .049, f'Only available   {score["available_only"]}', 12.5, ORANGE, True)
    text(.54, .049, f'Same outcome   {score["no_contribution"]}', 12.5, GRAY)
    text(.965, .049, f'Net   {score["net"]:+d}', 13, bold=True, align="right")
    return fig


def render(source, output):
    import matplotlib as mpl

    data = checked(source)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = draw(*data)
        fig.canvas.draw()
        boxes = []
        for text in fig.axes[0].texts:
            box = text.get_window_extent(fig.canvas.get_renderer())
            if (not fig.bbox.contains(box.x0, box.y0) or not fig.bbox.contains(box.x1, box.y1)
                    or any(box.overlaps(previous) for previous in boxes)):
                raise ValueError("Clipped or overlapping text at "+text.get_text())
            boxes.append(box)
        for fmt in ("png", "pdf"):
            path = output/("availability."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    sources = ("plan.json", "actions.json", "model-decisions.json", "analysis/scores.json", "analysis/widths.json")
    save(output/"manifest.json", dict(study=STUDY, files=files, raster_dpi=DPI, inches=[15, 11.8],
         sources={n: digest((source/n).read_bytes()) for n in sources}, matplotlib=mpl.__version__))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
