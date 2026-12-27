"""Draw the linked counts and the stage-level cost decomposition from public data."""

from html import escape
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
from rigidity_benchmark.menu_overlap import verify


INK = "#142F43"
MUTED = "#415C70"
LIGHT = "#DAE3E7"
RUST = "#A43E21"
TEAL = "#006456"
W = 1080


def signed(x):
    return f"{x:+d}".replace("-", "−") if x else "0"


def draw(data):
    data = verify(data)
    overlap = data["overlap"]
    hits = overlap["linked"]
    ledger = data["conditions"]
    rows = [("第 61 轮", ledger["v61"]["assigned-4"]),
            ("第 62 轮 A4", ledger["v62"]["A4"])]
    a, b = (overlap["margins"][k] for k in ("A4", "B4"))
    n = overlap["histories"]
    desc = (f"原价表和同价表分别有 {a} 和 {b} 份经历出现漏查且多付，"
            f"交集 {hits['both']} 份。第 61 轮预付低档和第 62 轮原价表总账都多出 12，分步贡献不同。")
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="842" viewBox="0 0 {W} 842"',
           ' role="img" aria-labelledby="title description">',
           '<title id="title">同样的次数和总费用，具体是哪几次、哪一步？</title>',
           f'<desc id="description">{escape(desc)}</desc>',
           '<rect width="1080" height="842" fill="#fcfcfa"/>',
           '<g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif">']

    def text(x, y, label, size=18, color=INK, bold=False, align="start"):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{700 if bold else 400}" '
                   f'fill="{color}" text-anchor="{align}">{escape(str(label))}</text>')

    def block(x, y, width, height, color):
        svg.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="5" fill="{color}"/>')

    def line(x, y, dx, dy=0):
        svg.append(f'<path d="M{x} {y}l{dx} {dy}" stroke="{LIGHT}"/>')

    def middle(x, y, label, size=18, color=MUTED, bold=False):
        text(x, y, label, size, color, bold, "middle")

    text(42, 55, "两张表各有三次漏查，多付的是同一批经历吗？", 29, INK, True)
    text(1036, 53, "第 62 轮", 18, MUTED, False, "end")
    text(43, 94, "同一份经历下，仅事实时检查，附流程时放弃，并且附流程的账单更贵，才计一次。", 19, MUTED)
    line(42, 119, 996)
    text(43, 163, "原表 A4", 18, MUTED, True)
    middle(303, 163, "同价 B4 · 漏查")
    middle(525, 163, "同价 B4 · 未漏查")
    for i, label in enumerate(("漏查", "未漏查")):
        middle(105, 237 + 98*i, label, 21, INK, True)
    cells = [("both", "两张都漏", "#F4DDD0", RUST), ("A_only", "仅原表", "#EEF2F4", INK),
             ("B_only", "仅同价表", "#EEF2F4", INK), ("neither", "两张都没漏", "#DCEFE9", TEAL)]
    for i, (key, label, background, shade) in enumerate(cells):
        x = 197 + 222*(i % 2)
        y = 184 + 98*(i // 2)
        block(x, y, 212, 90, background)
        middle(x+106, y+40, hits[key], 32, shade, True)
        middle(x+106, y+70, label, 17, shade)

    text(685, 206, f"共 {n} 份经历", 20, INK, True)
    text(685, 256, f"{hits['both']} 份", 29, RUST, True)
    text(773, 255, "两张表都多付", 20)
    text(685, 301, f"{overlap['switches']} 份", 29, INK, True)
    text(773, 300, "只在其中一张表多付", 20)
    text(685, 346, f"{hits['neither']} 份", 29, TEAL, True)
    text(773, 345, "两张表都达到最低价", 20)
    text(43, 417, "只改一条备选路线的报价，预付对象不变。两张表的检查后最低价都是 64，放弃后最低价都是 68。", 18, MUTED)
    line(42, 449, 996)

    text(42, 503, "总账都多出 12，损失发生在哪一步？", 27, INK, True)
    text(43, 543, "两轮都用原表，系统已预付旧路线，换路损失为 4。每行分别按八对任务计算附流程减仅事实。", 18, MUTED)
    middle(377, 604, "决定是否检查", 18, MUTED, True)
    middle(692, 604, "最后选路", 18, MUTED, True)
    middle(947, 604, "总账差", 18, MUTED, True)
    for x in (232, 744):
        line(x, 623, 0, 122)
    for i, (label, row) in enumerate(rows):
        y = 655 + i*64
        text(43, y+3, label, 19, INK, True)
        for start, cost in ((232, row["second"]), (744, row["final"])):
            width = 12*abs(cost)
            if cost:
                block(start if cost > 0 else start-width, y-21, width, 32, RUST if cost > 0 else TEAL)
            x = start + 12*cost + (14 if cost >= 0 else -14)
            text(x, y+2, signed(cost), 21, RUST if cost > 0 else TEAL if cost < 0 else INK,
                 True, "end" if cost < 0 else "start")
        middle(947, y+4, signed(row["excess"]), 25, INK, True)
    line(42, 765, 996)
    text(43, 807, "正值表示附流程一侧多损失，负值表示仅事实一侧多损失。单位为模拟费用。各轮独立，未合并。", 17, MUTED)
    return "\n".join([*svg, "</g>", "</svg>"])+"\n"


if __name__ == "__main__":
    sys.stdout.buffer.write(draw(json.loads((HERE/"summary.json").read_bytes())).encode("utf-8"))
