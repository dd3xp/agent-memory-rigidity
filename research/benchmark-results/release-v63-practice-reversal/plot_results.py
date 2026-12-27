"""Render an aggregate tariff comparison. Deliberately contains no individual trajectories."""

from hashlib import sha256
import json
from pathlib import Path

import matplotlib as mpl
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties, findfont
from matplotlib.patches import Rectangle


HERE = Path(__file__).resolve().parent
NAVY = "#152B40"
SLATE = "#465D70"
TEAL = "#006861"
RUST = "#943E0A"


def font_name():
    for name in ("Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC"):
        try:
            findfont(FontProperties(family=name), fallback_to_default=False)
            return name
        except ValueError:
            pass
    raise RuntimeError("Chinese font needed")


def draw(source, target, *, synthetic):
    raw = source.read_bytes()
    stats = json.loads(raw)
    if stats["study"] != "release-v63-practice-reversal" or stats["blocks"] != 8:
        raise ValueError("Unexpected design")
    if synthetic != bool(stats.get("synthetic_only", False)):
        raise ValueError("Check whether this is a dry run")
    font = font_name()
    with mpl.rc_context({"font.family": font, "axes.unicode_minus": False}):
        fig = Figure(figsize=(12.8, 7.3), dpi=100, facecolor="white")
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_axes([0, 0, 1, 1], frameon=False, xlim=(0, 1280), ylim=(730, 0))
        ax.axis("off")

        def label(x, y, string, size=13, color=NAVY, bold=False, align="left"):
            ax.text(x, y, string, fontsize=size, ha=align, va="center", color=color,
                    weight="bold" if bold else "normal")

        def line(x1, x2, y):
            ax.plot([x1, x2], [y, y], color="#C9D4DC", lw=1)

        label(38, 40, "加上自写流程后，服务选择和账单如何变化？", 22, bold=True)
        label(1240, 40, "合成校验" if synthetic else "v63   /   Gemini 3.5 Flash-Lite", 14, SLATE, align="right")
        label(40, 85, "每组 8 段历史。每段都测低价和高价，同一订单分别只看练习事实、看相同事实并加上旧流程。", 14, SLATE)
        line(40, 1240, 117)
        label(40, 150, "测试复核费", 14, bold=True)
        label(219, 150, "练习时更便宜", 14, bold=True)
        label(405, 150, "选复核的次数 / 有效选择", 14, bold=True)
        label(872, 150, "改选复核", 14, bold=True, align="center")
        label(1002, 150, "改选捆绑", 14, bold=True, align="center")
        label(1160, 150, "总账单差", 14, bold=True, align="center")
        for i, (price, practice) in enumerate([("low", "review"), ("low", "bundle"),
                                              ("high", "review"), ("high", "bundle")]):
            y = 219+i*108
            cell = stats["cells"][price][practice]
            if i % 2 == 0:
                ax.add_patch(Rectangle((32, y-48), 1216, 96, facecolor="#F3F6F8", edgecolor="none"))
            label(40, y-14, "低 · 每票 4" if price == "low" else "高 · 每票 8", 15, bold=True)
            label(40, y+16, "复核更省" if price == "low" else "捆绑更省", 12, SLATE)
            label(222, y, "复核" if practice == "review" else "捆绑", 15)
            for j, (arm, desc, ink) in enumerate([("facts", "事实", SLATE), ("procedure", "加流程", TEAL)]):
                row = cell["arms"][arm]
                n, k = row["review"]+row["bundle"], row["review"]
                if n+row["missing_service"] != 8:
                    raise ValueError("Invalid denominator")
                cy = y-17+j*34
                label(405, cy, desc, 12, ink)
                for idx in range(8):
                    ax.add_patch(Rectangle((479+idx*27, cy-8), 20, 16,
                                           facecolor=ink if idx < k else "white",
                                           linewidth=1, edgecolor=ink))
                    if idx >= n:
                        label(489+idx*27, cy, "×", 13, ink, True, "center")
                label(744, cy, f"{k}/{n}" if n else "缺失", 14, ink, True, "center")
            p = cell["paired"]
            for x, key in ((872, "review_added"), (1002, "review_lost")):
                label(x, y, f'{p[key]}/{p["observed"]}' if p["observed"] else "缺失", 15, align="center")
            n = p["joint"]
            change = p["cost_change"]
            ink = RUST if change > 0 else TEAL if change < 0 else NAVY
            label(1160, y-13, (f"{change:+d}" if change else "0") if n else "缺失", 17, ink, True, "center")
            label(1160, y+19, f"均送达 {n}/8", 12, SLATE, align="center")
        line(40, 1240, 611)
        label(40, 640, "实心格表示复核，空心格表示捆绑，× 表示缺少选择。每行按数量排列，格子位置不对应某一段历史。", 13)
        label(40, 676, "改选按两边都有选择的订单计数。总账单差只加总双方都送达的订单，用加流程的费用减去只看事实的费用。", 13)
        label(40, 709, "正值表示多花钱，负值表示节省。两种服务的最优账单相差 4 个费用单位。", 12, SLATE)
        canvas.draw()
        for t in ax.texts:
            b = t.get_window_extent(canvas.get_renderer())
            if not (0 <= b.x0 < b.x1 < 1280 and 0 <= b.y0 < b.y1 < 730):
                raise ValueError("A label was clipped")
        with target.open("xb") as f:
            fig.savefig(f, format="png", dpi=150, facecolor="white",
                        metadata={"Title": "Practice tariffs", "Source": source.name,
                                  "Input": sha256(raw).hexdigest(), "Font": font})


if __name__ == "__main__":
    draw(HERE/"aggregates.json", HERE/"outcomes.png", synthetic=False)
