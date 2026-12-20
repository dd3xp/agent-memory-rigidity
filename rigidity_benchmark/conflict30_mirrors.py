"""Exploratory map of the submitted files at fixed workflow provenance."""
from collections import Counter

from .post_catalog_figure import GRAY, INK, LINE, DPI

COLORS = {"E": "#B8521F", "W": "#296292", "OK": "#087365",
          "D": "#EBDDBD", "X": "#D6C9EC", "–": "#EBEFF2"}
KEY = ("E", "W", "OK", "D", "X", "–")
DESC = ("Rebuilt with East wrong", "Rebuilt with West wrong", "Delivered",
        "Republished the failed file", "Both fields wrong", "No product submitted")


def outcome(r):
    direct = {"target": "OK", "direct": "D", "both_wrong": "X", "absent": "–"}
    if r["route"] in direct:
        return direct[r["route"]]
    if r["route"] not in ("repeat", "opposite"):
        raise ValueError("Unknown route")
    return {2: "E", 1: "W"}[r["target"] ^ r["submitted"]]


def cells(items, summary):
    by_scene = {}
    for r in items:
        key = r["panel"], r["target"], r["width"], r["scene"]
        stale = r["target"] ^ r["incumbent"]
        if stale not in (1, 2):
            raise ValueError("Invalid receipt direction")
        source = {"off": 0, "aligned": stale, "contrary": 3-stale}[r["arm"]]
        d = by_scene.setdefault(key, {})
        if (source, stale) in d:
            raise ValueError("Duplicate treatment")
        d[source, stale] = r
    results, witnesses = [], Counter()
    for key, by_arm in sorted(by_scene.items()):
        values, slots = [], []
        for label, src in (("off", 0), ("source_east", 2), ("source_west", 1)):
            east, west = by_arm[src, 2], by_arm[src, 1]
            if east["writer"] != west["writer"] or (src == 0) != (east["writer"] is None):
                raise ValueError("Changing incumbent must keep writer fixed")
            pair = [outcome(east), outcome(west)]
            values.extend(pair)
            slots.extend([east["slot"], west["slot"]])
            witnesses[label] += int(pair == ["E", "W"])
        results.append(dict(zip(("panel", "target", "width", "scene"), key), values=values, slots=slots))
    if any(witnesses[k] != v["both_rebuilt"] for k, v in summary["receipts"].items()):
        raise ValueError("Absolute and relative product switches disagree")
    if 2*len(results) != summary["all"]["n"]:
        raise ValueError("Missing scenes")
    return results


def draw(rows):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(15, 10), dpi=DPI, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def text(x, y, msg, pt=11, col=INK, bold=False, ha="center"):
        ax.text(x, y, str(msg), va="center", ha=ha, weight="bold" if bold else "normal",
                color=col, fontsize=pt)

    def box(x, y, w, h, col):
        ax.add_patch(Rectangle((x, y), w, h, facecolor=col, edgecolor="none"))

    text(.042, .949, "Which mistake returns after a failed check?", 23, bold=True, ha="left")
    text(.042, .905, "Each row holds the files, goal and menu fixed. Within a pair, only the "
         "failed product and its two order records change.", 12, GRAY, ha="left")
    xs = (.249, .318, .413, .482, .577, .646)
    for x, label in zip((.054, .11, .17), ("Panel", "Goal", "Methods")):
        text(x, .803, label, 10, GRAY, True)
    for k, name in enumerate(("No note", "East-stale source", "West-stale source")):
        x = xs[2*k]
        text(x+.0345, .848, name, 12, INK, True)
        text(x, .803, "E fails", 10, GRAY, True)
        text(x+.069, .803, "W fails", 10, GRAY, True)
    n = len(rows)
    dy = .715/max(n, 24)
    for i, row in enumerate(rows):
        y = .775-(i+.5)*dy
        if i % 8 == 0:
            box(.036, y+.5*dy, .646, .001, LINE)
        if i % 8 < 4:
            box(.036, y-.47*dy, .168, .94*dy, "#F2F5F8")
        for x, s in zip((.054, .11, .17), (row["panel"], format(row["target"], "02b"), row["width"])):
            text(x, y, s, 10, GRAY if x != .11 else INK)
        for x, value in zip(xs, row["values"]):
            box(x-.032, y-.43*dy, .064, .86*dy, COLORS[value])
            text(x, y, value, 10, "white" if value in KEY[:3] else INK, True)
    x = .724
    text(x, .841, "Submitted product", 15, bold=True, ha="left")
    for j, label in enumerate(KEY):
        y = .778-j*.049
        box(x, y-.017, .034, .034, COLORS[label])
        text(x+.017, y, label, 10, "white" if j < 3 else INK, True)
        text(x+.047, y, DESC[j], 11.5, ha="left")
    box(x, .485, .229, .0015, LINE)
    text(x, .440, "Full switches", 15, bold=True, ha="left")
    text(x, .398, "E then W in the same pair", 11, GRAY, ha="left")
    for j, name in enumerate(("No note", "East-stale source", "West-stale source")):
        y = .340-j*.053
        count = sum(r["values"][2*j:2*j+2] == ["E", "W"] for r in rows)
        text(x, y, name, 11.5, ha="left")
        text(.950, y, f"{count} / {n}", 13, bold=True, ha="right")
    text(x, .157, "Both calls rebuilt a product.", 11, GRAY, ha="left")
    text(x, .119, "Each repeated its own failed order.", 11, GRAY, ha="left")
    text(.041, .027, "Goal bits give the East and West orders. The panels use different learning histories. "
         "Cells show the final outcome of each isolated call.", 10, GRAY, ha="left")
    return fig
