"""Within-history delivery contrasts at one to four available methods, from empty starts."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .post_catalog_figure import BLUE, GRAY, INK, LINE, ORANGE, DPI
from .rebuild_design import ARMS, GOALS, STUDY
from .rebuild_figure import checked
from .runner import load, save


WIDTHS = (1, 2, 3, 4)


def _pair(rows, control):
    help_count = sum(r["note"]["delivered"] and not r[control]["delivered"] for r in rows)
    hurt = sum(r[control]["delivered"] and not r["note"]["delivered"] for r in rows)
    joint = sum(r["note"]["delivered"] and r[control]["delivered"] for r in rows)
    return dict(gains=help_count, losses=hurt, both=joint,
                neither=len(rows)-help_count-hurt-joint,
                workflow_minus_control=(help_count-hurt)/len(rows) if rows else None)


def gradient(grid, owners, goals, control):
    """Four paired differences per eligible history, oriented toward workflow benefit."""
    changes = {}
    for h in owners:
        def difference(w):
            rows = [grid[h, w, g] for g in goals]
            return _pair(rows, control)["workflow_minus_control"]

        changes[h] = [difference(w) for w in WIDTHS]
    shift = {h: row[-1]-row[0] for h, row in changes.items()}
    total = sum(shift.values())
    n = len(owners)
    return dict(owner_profiles=changes, four_minus_one=total/n if n else None,
                more_helpful=sum(v > 0 for v in shift.values()),
                less_helpful=sum(v < 0 for v in shift.values()),
                tied=sum(v == 0 for v in shift.values()),
                omitting={h: (total-v)/(n-1) if n > 1 else None for h, v in shift.items()})


def compute(enrolled, grid):
    owners = [r["owner"] for r in enrolled if r["staged"]]
    if (len(set(owners)) != len(owners) or
            set(grid) != {(h, w, g) for h in owners for w in WIDTHS for g in GOALS} or
            any(set(row) != set(ARMS) for row in grid.values())):
        raise ValueError("Not a complete paired menu")
    data = dict(study=STUDY, histories=len(owners), exploratory=True)
    for key, goals in (("stable", GOALS[:1]), ("changed", GOALS[1:])):
        levels = []
        for w in WIDTHS:
            rows = [grid[h, w, g] for h in owners for g in goals]
            wins = {a: sum(r[a]["delivered"] for r in rows) for a in ARMS}
            levels.append(dict(width=w, pairs=len(rows), deliveries=wins,
                               versus_record=_pair(rows, "record"), versus_facts=_pair(rows, "facts")))
        data[key] = dict(levels=levels, versus_record=gradient(grid, owners, goals, "record"),
                         versus_facts=gradient(grid, owners, goals, "facts"))
    return data


def draw(data):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    fig = Figure(figsize=(14.5, 7.65), dpi=DPI, facecolor="white")
    FigureCanvasAgg(fig)
    fig.text(.047, .922, "Deliveries from an empty workspace", fontsize=20, weight="bold", color=INK)
    fig.text(.954, .925, "Gemini 3.5 Flash-Lite    /    V23", ha="right", fontsize=11, color=GRAY)
    fig.text(.047, .86, "One acceptable product at each width. Every listed method can make it at the same minimum cost.",
             color=GRAY, fontsize=12)
    marks = (("facts", "Facts only", "o", BLUE), ("record", "Added record", "s", "#006653"),
             ("note", "Own workflow", "D", ORANGE))
    for i, (key, title) in enumerate((("stable", "Stable contract"), ("changed", "One side changed"))):
        x = .084+.482*i
        fig.text(x, .708, title, color=INK, weight="bold", size=14)
        ax = fig.add_axes((x, .252, .385, .423))
        ax.set(xlim=(.5, 4.5), ylim=(-7, 115))
        ax.set_yticks([0, 25, 50, 75, 100], ["0", "25", "50", "75", "100%"])
        ax.set_xticks(WIDTHS)
        ax.tick_params(length=0, pad=8, labelsize=11, colors=GRAY)
        ax.spines[:].set_visible(False)
        ax.grid(axis="y", color=LINE, linewidth=.85)
        levels = data[key]["levels"]
        for idx, (arm, label, shape, color) in enumerate(marks):
            if i == 0:
                fig.text(.046+.192*idx, .794, ("●", "■", "◆")[idx]+"  "+label, color=color,
                         weight="bold", size=11)
            for row in levels:
                n = row["pairs"]
                if n:
                    k = row["deliveries"][arm]
                    xval, yval = row["width"]+.317*(idx-1), 100*k/n
                    ax.scatter(xval, yval, s=54, c=color, marker=shape, zorder=3)
                    ax.annotate(f"{k}/{n}", (xval, yval), xytext=(0, 9), textcoords="offset points",
                                size=8.35, weight="bold", ha="center", color=color,
                                bbox=dict(facecolor="white", edgecolor="none", pad=.3))
        if not data["histories"]:
            ax.text(2.5, 50, "No eligible histories", ha="center", va="center", color=GRAY)
        fig.text(x+.1925, .162, "Available methods", ha="center", color=GRAY, size=11)
        group = data[key]["versus_record"]
        stats = f'{group["more_helpful"]} higher    {group["tied"]} tied    {group["less_helpful"]} lower'
        fig.text(x+.1925, .04, stats, weight="bold", color=INK, ha="center", size=11.5)
    fig.text(.52, .092, "Within each history, how did the workflow advantage over the added record change from one method to four?",
             ha="center", color=GRAY, fontsize=11)
    return fig


def render(source, output):
    import matplotlib as mpl

    enrolled, grid, _, _ = checked(source)
    data = compute(enrolled, grid)
    levels = load(source/"analysis/strata.json")["strata"]
    for key in ("stable", "changed"):
        for row in data[key]["levels"]:
            cell = levels.get(f'{key}_w{row["width"]}')
            if row["pairs"] and (cell["states"] != row["pairs"] or
                    row["deliveries"] != {a: cell["arms"][a]["delivered"] for a in ARMS}):
                raise ValueError("Inconsistent method counts")
    inputs = ("plan.json", "actions.json", "model-decisions.json", "analysis/strata.json")
    data["input_sha256"] = {n: digest((source/n).read_bytes()) for n in inputs}
    output.mkdir(exist_ok=False, parents=True)
    save(output/"width.json", data)
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = draw(data)
        fig.canvas.draw()
        boxes = []
        labels = list(fig.texts)
        for ax in fig.axes:
            labels.extend([*ax.texts, *ax.get_xticklabels(), *ax.get_yticklabels()])
        for label in labels:
            box = label.get_window_extent(fig.canvas.get_renderer())
            if (not fig.bbox.contains(box.x0, box.y0) or not fig.bbox.contains(box.x1, box.y1)
                    or any(box.overlaps(b) for b in boxes)):
                raise ValueError("Clipped or overlapping text at "+label.get_text())
            boxes.append(box)
        for fmt in ("png", "pdf"):
            meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
            fig.savefig(output/("width."+fmt), format=fmt, metadata=meta)
        fig.clear()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
