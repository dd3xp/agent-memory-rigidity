"""Draw the four mirror contrasts and the complete-block openness replication offline."""
from argparse import ArgumentParser
from pathlib import Path
from statistics import mean

from research.build_reuse import digest
from .mirror_design import BLOCKS, LEVELS, PHYSICAL, STUDY
from .mirror_score import contrast, openness, paired_grid
from .post_catalog_analysis import world_summary
from .post_catalog_figure import BLUE, GRAY, INK, LINE, ORANGE, DPI
from .runner import load, save

ORDER = ("AA", "BA", "BB", "AB")
METRICS = {"immediate": "Immediate delivery", "wrong": "Wrong first order", "exact": "Final delivery"}


def checked(source):
    rows, s = (load(source / (k+".json")) for k in ("assignments", "summary"))
    expected = {(b, k, l) for b in range(1, BLOCKS+1) for k in ORDER for l in LEVELS}
    if (s["study"] != STUDY or len(rows) != len(expected)
            or {(r["block"], r["cell"], r["level"]) for r in rows} != expected):
        raise ValueError("Missing or unregistered mirror observations")
    support = paired_grid(rows)
    for r in rows:
        if (r["cell"] != r["learned"] + r["current"] or r["world"] != PHYSICAL[r["current"]]
                or r["matched"] != ((r["block"], r["level"]) in support)):
            raise ValueError("Incorrect direction or eligibility")
    points = {"immediate": s["primary"], **s["secondary"]}
    if any(contrast(rows, key) != points[key] for key in METRICS) or openness(rows) != s["openness"]:
        raise ValueError("Inconsistent contrasts")
    for k in ORDER:
        if world_summary([r for r in rows if r["cell"] == k]) != s["cells"][k]:
            raise ValueError("Inconsistent cell")
    return s, points


def draw(s, points):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    fig = Figure(figsize=(11, 7.7), dpi=DPI)
    FigureCanvasAgg(fig)
    canvas = fig.add_axes((0, 0, 1, 1))
    canvas.set(xlim=(0, 1), ylim=(0, 1))
    canvas.axis("off")

    def label(x, y, text, size=10, color=INK, bold=False, align="left"):
        canvas.text(x, y, text, ha=align, va="center", color=color,
                    weight="bold" if bold else "normal", fontsize=size)

    def val(d):
        return f"{100*d:+.1f}" if abs(d) > 1e-12 else "0.0"

    primary = s["primary"]
    label(.043, .949, "How does an old procedure change the next decision?", 17, bold=True)
    label(.043, .899, f'Note minus facts, percentage points    /    {primary["quartets"]} of 32 matched quartets'
          f'    /    {primary["blocks"]} of 8 acquisition blocks', 10.5, GRAY)
    canvas.plot([.043, .958], [.863, .863], color=LINE, lw=.9)
    label(.043, .816, "Learned → current", 10.5, bold=True)
    heights = (.747, .677, .588, .518)
    for k, y in zip(ORDER, heights):
        stable = k[0] == k[1]
        color = BLUE if stable else ORANGE
        label(.043, y, f"{k[0]} → {k[1]}", 11.8, color, True)
        label(.116, y, "Stable" if stable else "Changed", 9.5, GRAY)
    for i, (metric, name) in enumerate(METRICS.items()):
        x = .231 + .255*i
        label(x+.105, .816, name, 11, bold=True, align="center")
        left, right = x, x+.164
        for tick in (-1, 0, 1):
            at = left + (tick+1)*.082
            canvas.plot([at, at], [.484, .778], color=GRAY if tick == 0 else LINE, lw=.8)
            label(at, .461, ["−100", "0", "+100"][tick+1], 8.6, GRAY, align="center")
        canvas.plot([left, right+.052], [.633, .633], lw=.8, color=LINE)
        item = points[metric]
        for k, y in zip(ORDER, heights):
            color = BLUE if k[0] == k[1] else ORANGE
            if item["block_mean"] is None:
                label(right+.053, y, "n/a", 9.6, GRAY, align="right")
                continue
            for b in item["by_block"]:
                dx = b["effects"][k]
                at = left + (dx + 1)*.082
                canvas.scatter(at, y+(b["block"]-4.5)*.006, s=13, color=color, alpha=.42, lw=0, zorder=3)
            d = item["block_mean"][k]
            canvas.scatter(left+(d+1)*.082, y, s=67, marker="D", color=color,
                           edgecolor="white", lw=.8, zorder=4)
            label(right+.058, y, val(d), 9.8, color, True, "right")
    label(.043, .412, "Dots show individual blocks. Diamonds give each block equal weight."
          " A positive change in wrong order means more errors.", 9.2, GRAY)
    canvas.plot([.043, .958], [.379, .379], color=LINE, lw=.9)
    more = s["openness"]
    n = len(more["complete_blocks"])
    label(.043, .337, "Changed rules across the four menu levels", 13, bold=True)
    label(.043, .296, f"Final delivery, note minus facts in percentage points    /    {n} of 8 blocks with all four levels",
          9.6, GRAY)
    effects = more["changed_effects"]
    if n:
        rows = {}
        for key in ("AB", "BA"):
            blocks = effects[key]["by_block"]
            rows[key] = [mean(v["levels"][i] for v in blocks.values()) for i in range(4)]
        limit = max(.25, max(abs(x) for values in rows.values() for x in values))
        limit = min(1, (int((limit-.00001)*4)+1)/4)
        axes = fig.add_axes((.088, .112, .382, .135))
        axes.set(xlim=(.78, 4.22), ylim=(-limit*1.17, limit*1.17))
        axes.axhline(0, color=GRAY, lw=.7)
        axes.axvline(2.5, color=LINE, lw=1, ls="--")
        axes.set_xticks(LEVELS)
        axes.set_yticks([-limit, 0, limit], [f"−{limit*100:g}", "0", f"+{limit*100:g}"])
        axes.tick_params(length=0, colors=GRAY, labelsize=9)
        for edge in axes.spines.values():
            edge.set_visible(False)
        label(.279, .054, "Number of equally cheap methods", 9.5, GRAY, align="center")
        for x, title in ((.533, "Change"), (.711, "1–2"), (.818, "3–4"), (.934, "High − low")):
            label(x, .242, title, 9.3, GRAY, True, align="left" if x < .6 else "right")
        for i, (key, color, style) in enumerate((("AB", ORANGE, "o-"), ("BA", "#605099", "s--"),
                                                 ("AB_BA", INK, ""))):
            y = .19-i*.056
            if style:
                axes.plot(LEVELS, rows[key], style, color=color, lw=1.6, markersize=5 if i else 8,
                          markerfacecolor=color if i else "white", zorder=2+i)
                canvas.plot([.533, .563], [y, y], style, color=color, lw=1.5, markersize=5 if i else 8,
                            markerfacecolor=color if i else "white", markevery=[0])
                label(.578, y, key[0]+" → "+key[1], 10, color, True)
            else:
                label(.533, y, "Mean", 10, color, True)
            for x, metric in ((.711, "lower"), (.818, "upper"), (.934, "upper_minus_lower")):
                label(x, y, val(effects[key][metric]), 10, color, True, "right")
    else:
        label(.043, .19, "No block supports the preregistered comparison across all levels.", 11, GRAY)
    return fig


def render(source, output):
    import matplotlib as mpl
    summary, points = checked(source)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = draw(summary, points)
        fig.canvas.draw()
        for text in fig.findobj(mpl.text.Text):
            if not text.get_visible() or not text.get_text():
                continue
            box = text.get_window_extent(fig.canvas.get_renderer())
            if box.x0 < -1 or box.y0 < -1 or box.x1 > fig.bbox.width+1 or box.y1 > fig.bbox.height+1:
                raise ValueError("Label outside figure")
        for fmt in ("png", "pdf"):
            path = output / ("mirror."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    save(output/"manifest.json", {
        "study": STUDY, "mode": summary["mode"], "files": files, "raster_dpi": DPI,
        "sources": {n: digest((source/n).read_bytes()) for n in ("summary.json", "assignments.json")},
        "matplotlib": mpl.__version__, "unit": "Matched acquisition blocks, equally weighted",
        "openness": "Only blocks with complete quartets at all four menu levels",
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.analysis, args.output)
