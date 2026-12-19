"""Show the first order, delivery and matched openness effects in the source intervention."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .post_catalog_figure import BLUE, GRAY, INK, LINE, ORANGE, DPI
from .runner import load, save
from .source_analysis import describe
from .source_design import BLOCKS, LEVELS, PHYSICAL, STUDY
from .source_score import arm_for, contrast, openness, support


def checked(source):
    rows, s = (load(source / (k+".json")) for k in ("assignments", "summary"))
    expected = {(b, k, l) for b in range(1, BLOCKS+1) for k in PHYSICAL for l in LEVELS}
    if (s["study"] != STUDY or len(rows) != len(expected)
            or {(r["block"], r["current"], r["level"]) for r in rows} != expected
            or contrast(rows) != s["primary"] or openness(rows) != s["openness"]):
        raise ValueError("Summary differs from the assignments")
    pairs = support(rows)
    for c in PHYSICAL:
        if describe([p[c] for p in pairs.values()]) != s["cells"][c]["matched"]:
            raise ValueError("Inconsistent counts")
    return s


def signed(d):
    if d is None:
        return "—"
    return f"{100*d:+.1f}" if d else "0"


def draw(s):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(12.8, 8.2), dpi=DPI)
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def label(x, y, text, size=10, color=INK, bold=False, align="left"):
        ax.text(x, y, text, ha=align, va="center", color=color,
                weight="bold" if bold else "normal", fontsize=size)

    def rule(y):
        ax.plot([.04, .96], [y, y], color=LINE, lw=.9)

    primary = s["primary"]
    n = primary["pairs"]
    label(.04, .952, "When does past experience change the first processing order?", 17, bold=True)
    label(.04, .905, f'After voluntary inspection   /   {n} of 32 matched states per current rule'
          f'   /   {primary["blocks"]} of 8 acquisition blocks', 11, GRAY)
    rule(.87)
    label(.04, .832, "Current rule", 10, bold=True)
    label(.28, .832, "History shown", 10, bold=True)
    colors = (BLUE, ORANGE, "#BCC9D3")
    for x, caption, color in zip((.435, .543, .642), ("Correct", "Wrong", "No operation"), colors):
        ax.add_patch(Rectangle((x, .824), .012, .016, color=color))
        label(x+.018, .832, caption, 9.5)
    for x, title in ((.845, "Immediate"), (.93, "Final")):
        label(x, .832, title, 10, INK, True, "center")

    for c, top, phrase in (("A", .785, "Replay then select"), ("B", .536, "Select then replay")):
        label(.04, top, c + "   " + phrase, 11, INK, True)
        label(.04, top-.045, f"Counts out of {n}", 9.5, GRAY)
        totals = s["cells"][c]["matched"]["totals"]
        arms = ["bare", *(arm_for(c, k, m) for k in ("trace", "note") for m in (True, False))]
        for i, a in enumerate(arms):
            v = totals[a]
            y = top - .043*i
            name = "No history" if not i else a.split("_")[0].title()+" "+a[-1]
            color = INK if not i else BLUE if a.endswith(c) else ORANGE
            label(.28, y, name, 10.3, color, True)
            if i:
                label(.366, y, "same" if a.endswith(c) else "changed", 8.8, GRAY)
            left = .435
            for k, shade in zip(("correct", "wrong", "no_operation"), colors):
                count = v[k]
                if not count:
                    continue
                width = .343 * count/n
                ax.add_patch(Rectangle((left, y-.015), width, .03, facecolor=shade))
                if width >= .01:
                    label(left+.5*width, y, str(count), 8 if count == 1 else 9, INK if k == "no_operation" else "white", True, "center")
                left += width
            for x, k in ((.845, "immediate"), (.93, "exact")):
                label(x, y, str(v[k]) if n else "—", 11, INK, True, "center")
        rule(top-.211)

    block_count = len(s["openness"]["complete_blocks"])
    label(.04, .277, "Wrong first order", 11.5, INK, True)
    label(.04, .211, signed(primary["effect"]) + " pp", 20, ORANGE if (primary["effect"] or 0) > 0 else BLUE, True)
    label(.04, .155, "Outdated note minus no history", 10, GRAY)
    label(.04, .117, "Equal weight per block", 10, GRAY)
    label(.04, .079, "Exact two-sided reference", 9.5, GRAY)
    ref = primary["sharp_null"]
    label(.04, .043, "p = "+(f'{ref["p_two_sided"]:.4g}' if ref else "—"), 10, INK, True)

    label(.407, .277, f"Final delivery by number of tied methods   /   {block_count} complete blocks", 11.5, INK, True)
    label(.407, .236, "Outdated history minus no history, percentage points", 9.8, GRAY)
    label(.407, .193, "Shown → current", 9.8, bold=True)
    xs = (.633, .696, .759, .822, .917)
    for x, name in zip(xs, ("1", "2", "3", "4", "High − low")):
        label(x, .193, name, 9.8, INK, True, "center")
    for i, key in enumerate(("trace_B_on_A", "note_B_on_A", "trace_A_on_B", "note_A_on_B")):
        y = .153 - .036*i
        label(.407, y, key.replace("_on_", " → ").replace("_", " ").title(), 9.9)
        entry = s["openness"]["delivery_effects"][key]
        for x, value in zip(xs, [*entry["levels"], entry["upper_minus_lower"]]):
            label(x, y, signed(value), 9.6, GRAY if not value else BLUE if value > 0 else ORANGE, True, "center")
    return fig


def render(source, output):
    import matplotlib as mpl
    summary = checked(source)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = draw(summary)
        fig.canvas.draw()
        for text in fig.findobj(mpl.text.Text):
            if not text.get_visible() or not text.get_text():
                continue
            box = text.get_window_extent(fig.canvas.get_renderer())
            if box.x0 < -1 or box.y0 < -1 or box.x1 > fig.bbox.width+1 or box.y1 > fig.bbox.height+1:
                raise ValueError("Label outside figure")
        for fmt in ("png", "pdf"):
            path = output / ("sources."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    save(output/"manifest.json", {
        "study": STUDY, "files": files, "raster_dpi": DPI,
        "sources": {n: digest((source/n).read_bytes()) for n in ("summary.json", "assignments.json")},
        "matplotlib": mpl.__version__, "unit": "Matched states for counts, equal acquisition blocks for the registered effect",
        "openness": "Only blocks with both current rules at all four menu levels",
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.analysis, args.output)
