"""Descriptive method-count contrasts from the two equal-cost, inspected cohorts."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path

from research.build_reuse import digest
from . import incumbent_design, reminder_design
from .runner import load, save


WIDTHS = (1, 2, 3, 4)
GOALS = ("neither", "east", "west")


def common(source, design):
    """Keep F and W only. Join on the same history, menu, goal and frozen decision slot."""
    if source["study"] != design.STUDY:
        raise ValueError("Unexpected cohort")
    schedule = {g["name"]: g for g in design.plan()["schedule"]}
    histories = defaultdict(dict)
    for row in source["blocks"]:
        group = schedule[row["group"]]
        width, owner = row["width"], row["owner"]
        if (width != group["width"] or owner != group["owner"] or width in histories[owner]
                or set(row["arms"]) != set(design.ARMS)):
            raise ValueError("Changed assignment")
        for spec in group["sequence"]:
            actual = row["arms"][spec["arm"]][spec["goal"]]
            if actual["slot"] != spec["slot"] or type(actual["direct"]) is not bool:
                raise ValueError("Unexpected slot or action")
        pairs = {}
        for goal in GOALS:
            f, w = (row["arms"][arm][goal] for arm in ("facts", "note"))
            f_ok, w_ok = (row["accepted_by"] == goal for row in (f, w))
            pairs[goal] = dict(f=int(f_ok), w=int(w_ok),
                               w_direct_loss=int(goal != "neither" and f_ok and w["direct"]),
                               f_direct_loss=int(goal != "neither" and w_ok and f["direct"]))
        histories[owner][width] = pairs
    if any(set(rows) != set(WIDTHS) for rows in histories.values()):
        raise ValueError("Missing menu in eligible history")
    return histories


def count(rows):
    if not rows:
        return dict(n=0, workflow_advantage=None)
    f = sum(r["f"] for r in rows)
    w = sum(r["w"] for r in rows)
    return dict(n=len(rows), f=f, w=w, workflow_advantage=(w-f)/len(rows),
                gains=sum(r["w"] > r["f"] for r in rows),
                losses=sum(r["w"] < r["f"] for r in rows),
                w_direct_loss=sum(r["w_direct_loss"] for r in rows),
                f_direct_loss=sum(r["f_direct_loss"] for r in rows))


def contrasts(histories):
    result = {}
    for state, goals in (("stable", GOALS[:1]), ("changed", GOALS[1:])):
        levels = [count([h[j][g] for h in histories for g in goals]) for j in WIDTHS]
        # Pair width 4 and 1 inside the very same learning history.
        effects = []
        for h in histories:
            def advantage(width):
                return sum(h[width][g]["w"]-h[width][g]["f"] for g in goals)
            effects.append(advantage(4)-advantage(1))
        result[state] = dict(widths=levels,
            w_minus_f_more_favorable_at_four=sum(e > 0 for e in effects),
            w_minus_f_less_favorable_at_four=sum(e < 0 for e in effects),
            tied=sum(e == 0 for e in effects),
            four_minus_one=sum(effects)/(len(effects)*len(goals)) if effects else None)
    return dict(histories=len(histories), **result)


def compute(prior, current):
    a = list(common(prior, incumbent_design).values())
    b = list(common(current, reminder_design).values())
    return dict(exploratory=True, model_calls=0, widths=list(WIDTHS), v21=contrasts(a),
                v22=contrasts(b), combined=contrasts(a+b))


def draw(data):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    fig = Figure(figsize=(12.4, 6.5), dpi=144, facecolor="white")
    FigureCanvasAgg(fig)
    ink, gray, line = "#152b39", "#455d6b", "#dbe3e8"
    fig.text(.064, .919, "When does adding the workflow help?", fontsize=20, weight="bold", color=ink)
    fig.text(.064, .85, "Change in delivery rate versus facts alone, in percentage points"
             "     /     Equal-cost methods", fontsize=12, color=gray)
    for i, (key, title) in enumerate((("stable", "Same rules"), ("changed", "One side changed"))):
        ax = fig.add_axes((.092+.48*i, .252, .38, .49))
        ax.set_title(title, loc="left", fontsize=14, fontweight="bold", color=ink, pad=12)
        ax.set_ylim(-109, 109)
        ax.set_yticks([-100, -50, 0, 50, 100], ["−100", "−50", "0", "+50", "+100"])
        ax.set_xlim(.5, 4.5)
        ax.set_xticks(WIDTHS)
        ax.set_xlabel("Available methods", color=gray, fontsize=11, labelpad=7)
        ax.tick_params(colors=gray, length=0, pad=8, labelsize=10)
        ax.spines[:].set_visible(False)
        ax.grid(axis="y", color=line, linewidth=.8)
        ax.axhline(0, color="#8495a1", linewidth=1.15)
        for cohort, color, shape, shift in (("v21", "#1c7476", "o", -.13), ("v22", "#b84b24", "s", .13)):
            group = data[cohort]
            y = [v["workflow_advantage"] for v in group[key]["widths"]]
            if None in y:
                continue
            values = [round(100*v, 1) for v in y]
            ax.scatter([k+shift for k in WIDTHS], values, marker=shape, s=60, color=color, zorder=3)
            for x, v in zip(WIDTHS, values):
                dx = -9 if shift < 0 else 9
                ax.annotate(f"{v:+.1f}" if v else "0", (x+shift, v),
                            xytext=(dx, -16 if v >= 90 else 9), textcoords="offset points",
                            color=color, ha="center", fontsize=9, weight="bold",
                            bbox=dict(facecolor="white", edgecolor="none", pad=.7))
    for i, (name, glyph, color) in enumerate((("v21", "●", "#1c7476"), ("v22", "■", "#b84b24"))):
        n = data[name]["histories"]
        fig.text(.064+.24*i, .074, f"{glyph}   {name}    {n} eligible histories", color=color, weight="bold", fontsize=11)
    fig.text(.94, .074, "One stable and two changed pairs per history at each width.",
             ha="right", color=gray, fontsize=9)
    return fig


def derive(source, output):
    import matplotlib as mpl

    names = ("v21-acceptance.json", "v22-acceptance.json")
    data = compute(*(load(source/n) for n in names))
    data["input_sha256"] = {n: digest((source/n).read_bytes()) for n in names}
    output.mkdir(exist_ok=False, parents=True)
    save(output/"width.json", data)
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = draw(data)
        fig.canvas.draw()
        texts = fig.texts + [label for ax in fig.axes for label in ax.texts]
        boxes = []
        for t in texts:
            box = t.get_window_extent(fig.canvas.get_renderer())
            if (not fig.bbox.contains(box.x0, box.y0) or not fig.bbox.contains(box.x1, box.y1)
                    or any(box.overlaps(b) for b in boxes)):
                raise ValueError("Text outside figure or overlapping")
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
    derive(args.source, args.output)
