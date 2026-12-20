"""One column per new state, with a separate tile for each exposure. Offline."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .post_catalog_figure import BLUE, GRAY, INK, LINE, ORANGE, DPI
from .rebuild_design import ARMS, STUDY, GOALS
from .rebuild_public import restore
from .reminder_score import balance
from .runner import load, save


KEY = {"S": ("Delivered", "#006653"), "R": ("Other mismatch", BLUE),
       "X": ("Old product rejected", "#A53709"), "O": ("No product sent", "#E0E6EB")}
LABELS = ("F   Facts only", "D   Added record", "W   Own workflow")


def code(obs):
    if obs["delivered"]:
        return "S"
    if obs["submitted"] is None:
        return "O"
    return "X" if obs["submitted"] == "neither" else "R"


def checked(source):
    plan = load(source/"plan.json")
    facts = load(source/"actions.json")
    ledger = load(source/"model-decisions.json")
    rows, scores, _ = restore(plan, facts, ledger)
    fit = balance(plan, ledger)
    if scores != load(source/"analysis/scores.json") or fit != load(source/"analysis/balance.json"):
        raise ValueError("Scores or length diagnostics differ")
    owners = {g["name"]: g for g in plan["schedule"]}
    grid = {}
    for row in rows:
        g = owners[row["group"]]
        grid.setdefault((g["owner"], g["width"], row["goal"]), {})[row["arm"]] = row["outcome"]
    if any(set(v) != set(ARMS) for v in grid.values()):
        raise ValueError("Incomplete cell")
    if len(grid) != scores["eligible"]*12:
        raise ValueError("Unbalanced grid")
    return facts["enrolled"], grid, scores["registered"], fit


def draw(enrolled, grid, score, fit):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(14.5, 9.5), dpi=DPI, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def text(x, y, msg, size=10, color=INK, bold=False, align="left"):
        ax.text(x, y, str(msg), va="center", ha=align, weight="bold" if bold else "normal",
                color=color, fontsize=size)

    def rect(x, y, width, height, color):
        ax.add_patch(Rectangle((x, y-height/2), width, height, facecolor=color, edgecolor="none"))

    text(.034, .951, "Rebuilding a release from an empty workspace", 18.5, bold=True)
    text(.965, .95, "Gemini 3.5 Flash-Lite    /    V23", 10.5, GRAY, align="right")
    text(.034, .906, "Each column within a history shows three independent decisions with the same empty start, current catalog and 19 actions.", 11.2)
    for j, (letter, (label, color)) in enumerate(KEY.items()):
        x = .034 + j*.192
        rect(x, .854, .021, .029, color)
        text(x+.0105, .854, letter, 9, INK if letter == "O" else "white", True, "center")
        text(x+.03, .854, label)
    text(.965, .854, "1–4 methods", 10, GRAY, align="right")
    rect(.034, .821, .931, .0015, LINE)
    text(.034, .787, "History", 10, bold=True)
    text(.106, .787, "Exposure", 10, bold=True)
    x0, step = .25, .202
    for j, title in enumerate(("Stable", "East changed", "West changed")):
        x = x0+j*step
        text(x+.087, .786, title, 11.5, bold=True, align="center")
        for k in range(4):
            text(x+.021+.044*k, .753, k+1, 9.5, GRAY, align="center")
    text(.91, .787, "Changed", 10, bold=True, align="center")
    text(.91, .753, "delivered / 8", 9.5, GRAY, align="center")
    for i, owner in enumerate(enrolled, 1):
        h = owner["owner"]
        y = .704 - (i-1)*.074
        text(.034, y, f"H{h}", 11, bold=True)
        if not owner["staged"]:
            text(.106, y, "No qualifying old success and workflow", color=GRAY)
        else:
            for a, arm in enumerate(ARMS):
                pos = y + (1-a)*.021
                text(.106, pos, LABELS[a], 9.1, GRAY)
                n = 0
                for j, goal in enumerate(GOALS):
                    for k in range(4):
                        result = grid[h, k+1, goal][arm]
                        n += int(goal != "neither" and result["delivered"])
                        letter = code(result)
                        x = x0 + step*j + .044*k
                        rect(x, pos, .042, .019, KEY[letter][1])
                        text(x+.021, pos, letter, 8.3, INK if letter == "O" else "white", True, "center")
                text(.91, pos, n, 9.2, bold=True, align="center")
        rect(.034, y-.037, .931, .001, LINE)
    text(.034, .114, "Changed states", 11.5, bold=True)
    text(.21, .114, f'{score["n"]} comparisons of W and D', 11)
    prob = score["two_sided_p"]
    text(.55, .114, "Exact two-sided p = " + ("undefined" if prob is None else f"{prob:.4g}"), 10.5, GRAY)
    text(.965, .114, "Token balance   " + ("passed" if fit["passed"] else "unconfirmed"),
         10.5, GRAY, True, "right")
    text(.034, .063, score["note_obsolete"], 16, ORANGE, True)
    text(.079, .063, "W sent old product, D delivered", 11)
    text(.422, .063, score["record_obsolete"], 16, BLUE, True)
    text(.467, .063, "D sent old product, W delivered", 11)
    text(.965, .063, f'Net   {score["net"]:+d}', 13, bold=True, align="right")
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
            path = output/("rebuild."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    sources = ("plan.json", "actions.json", "model-decisions.json", "analysis/scores.json", "analysis/balance.json")
    save(output/"manifest.json", dict(study=STUDY, files=files, raster_dpi=DPI, inches=[14.5, 9.5],
         sources={n: digest((source/n).read_bytes()) for n in sources}, matplotlib=mpl.__version__))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
