"""Render only the two artificial matchings in same-history-synthetic.json."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import matplotlib as mpl
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties, findfont
from matplotlib.patches import Rectangle


HERE = Path(__file__).resolve().parent
TITLE = "#152B40"
MUTED = "#465D70"
TEAL = "#006861"
RED = "#943E0A"


def draw(source, target):
    data = json.loads(source.read_bytes())
    if data["synthetic_only"] is not True or data["model_calls"] != 0:
        raise ValueError("Only the illustrative witness belongs in this figure")
    font = next((name for name in ("Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC")
                 if installed(name)), None)
    if not font:
        raise RuntimeError("Install a supported Chinese font before rendering")
    with mpl.rc_context({"font.family": font, "axes.unicode_minus": False}):
        fig = Figure(figsize=(12, 6.1), dpi=100, facecolor="white")
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_axes([0, 0, 1, 1], frameon=False, xlim=(0, 1200), ylim=(610, 0))
        ax.axis("off")

        def text(x, y, string, size=14, color=TITLE, bold=False, center=False):
            ax.text(x, y, string, ha="center" if center else "left", va="center",
                    fontsize=size, color=color, weight="bold" if bold else "normal")

        text(40, 38, "两档价格各看一次，会漏掉什么？", 22, TITLE, True)
        text(1030, 39, "合成示例", 15, RED, True)
        text(42, 88, "假设练习时捆绑最省钱。每列代表一段历史，箭头从只看事实指向加上自写流程后的选择。", 14, MUTED)
        ax.plot([42, 1156], [116, 116], color="#C5CDD6", lw=1)
        for i, (title, key) in enumerate((("A    两种行为落在相同的历史上", "linked_high"),
                                          ("B    两种行为落在不同的历史上", "linked_low"))):
            y = 154 + i*188
            cell = data[key]
            n, a, b, k = (cell[j] for j in ("n", "left", "right", "linked"))
            if not (n == 8 and max(0, a+b-n) <= k <= min(a, b)):
                raise ValueError("Inconsistent intersections")
            text(42, y, title, 15, TITLE, True)
            text(927, y, f"按价选择 → 都捆绑    {k}/{n}", 13, TITLE, True)
            matches = [(True, True)]*k + [(True, False)]*(a-k) + [(False, True)]*(b-k) + [(False, False)]*(n-a-b+k)
            for rank, level in enumerate(("high", "low")):
                cy = y+53+rank*54
                text(42, cy, "复核费高" if not rank else "复核费低", 14, MUTED)
                tally = Counter()
                for pos, events in enumerate(matches):
                    x = 179+pos*123
                    active = events[rank]
                    tint = ("#D9F1EC" if rank == 0 else "#FCE6D7") if active else "#F1F4F7"
                    ink = (TEAL if rank == 0 else RED) if active else MUTED
                    label = ("捆 → 捆" if rank == 0 else "拆 → 捆") if active else "拆 → 拆"
                    action = ("bundle/bundle" if rank == 0 else "review/bundle") if active else "review/review"
                    tally[action] += 1
                    ax.add_patch(Rectangle((x, cy-22), 112, 44, color=tint, linewidth=0))
                    text(x+56, cy, label, 14, ink, active, True)
                    if rank == 1 and all(events):
                        ax.add_patch(Rectangle((x-1, cy-77), 114, 100, fill=False, ec=TITLE, lw=1.5))
                if tally != data["paired_margins"][level]:
                    raise ValueError("A marginal table changed")
        ax.plot([42, 1156], [508, 508], color="#C5CDD6", lw=1)
        text(42, 542, "捆 = 捆绑派送      拆 = 选择允许拆单的复核服务      框内两行合起来，才符合从按价选择到两次都捆绑。", 13)
        text(42, 580, "两例每档都有 4 段历史符合该行的着色条件。仅凭这两项计数，交集可以是 0 至 4 段。", 13, MUTED)
        canvas.draw()
        for t in ax.texts:
            box = t.get_window_extent(canvas.get_renderer())
            if not (0 <= box.x0 < box.x1 < 1200 and 0 <= box.y0 < box.y1 < 610):
                raise ValueError("Out-of-bounds label")
        with target.open("xb") as f:
            fig.savefig(f, format="png", dpi=160, facecolor="white",
                        metadata={"Title": "Synthetic linked histories", "Source": source.name,
                                  "Input": sha256(source.read_bytes()).hexdigest(), "Font": font})


def installed(family):
    try:
        findfont(FontProperties(family=family), fallback_to_default=False)
    except ValueError:
        return False
    return True


if __name__ == "__main__":
    draw(HERE/"same-history-synthetic.json", HERE/"linked-example.png")
