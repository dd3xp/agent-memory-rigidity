"""Draw public next-action pairs from the verified aggregate tables."""

from html import escape
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[2]))

from rigidity_benchmark import timing61_check


LABELS = {"inspect": "检查", "stage_old": "付旧方案", "stage_other": "付其他", "missing": "缺失",
          "waive": "放弃检查"}
INK, SUBTLE = "#16334a", "#486376"
RUST, JADE = "#a44123", "#006b62"


def draw(main, prices, repeated):
    status = timing61_check.verify(main, prices, repeated)
    n = status["histories"]
    canvas = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1060" height="1050" '
        'viewBox="0 0 1060 1050" role="img" aria-labelledby="title desc">',
        '<title id="title">相同经验在两种退款条件下的首个自主决定</title>',
        '<desc id="desc">每格计同一份历史在仅看事实和另附旧流程时所做的两个决定。'
        '表下账单差仅计两边都交付的配对。</desc>',
        '<rect width="1060" height="1050" fill="#f6f9fa"/>',
        '<g font-family="Microsoft YaHei, PingFang SC, Noto Sans CJK SC, sans-serif">',
    ]

    def text(x, y, label, size=17, color=INK, bold=False, align="start"):
        canvas.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{650 if bold else 400}" '
                      f'fill="{color}" text-anchor="{align}">{escape(str(label))}</text>')

    def rect(x, y, width, height, color, radius=5):
        canvas.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" '
                      f'rx="{radius}" fill="{color}"/>')

    text(40, 52, "同一份经验，附上旧流程时怎么选？", 31, INK, True)
    text(40, 90, f"每表 {n} 份历史  ·  按行看仅有事实时的选择，按列看附流程时的选择。格内是历史数。", 18, SUBTLE)
    for x, label, color in [(40, "仅事实组首步最优", RUST), (316, "仅流程组首步最优", JADE),
                             (598, "两边首步同对或同错", "#c9dde5"), (880, "有缺失", "#dde1e6")]:
        rect(x, 115, 17, 17, color, 3)
        text(x+26, 130, label, color=SUBTLE)

    for start, top in (("free", 187), ("assigned", 615)):
        free = start == "free"
        text(40, top, "自主开局" if free else "系统已付旧方案押金", 23, INK, True)
        help_text = "两档都应先检查" if free else "损失 4 时应检查，损失 10 时应放弃检查"
        text(181 if free else 286, top, help_text, 18, SUBTLE)
        for left, price in ((40, 4), (546, 10)):
            matrix = prices[start]["choices"][str(price)]
            names = matrix["labels"]
            best = "inspect" if free or price == 4 else "waive"
            pairs = main["cells"][f"{start}-{price}"]["pairs"]
            height = 364 if free else 314
            rect(left, top+19, 474, height, "#ffffff", 10)
            text(left+22, top+57, f"改选损失 {price}", 20, INK, True)
            text(left+447, top+57, "另附旧流程 ↓", color=SUBTLE, align="end")
            text(left+22, top+100, "仅事实 →", 16, SUBTLE)
            pitch = 334//len(names)
            for j, name in enumerate(names):
                text(left+116+pitch*(j+.5), top+100, LABELS[name], 16, SUBTLE, align="middle")
            for i, row in enumerate(matrix["counts"]):
                a = names[i]
                y = top+113+i*50
                text(left+22, y+29, LABELS[a], 17)
                for j, count in enumerate(row):
                    b = names[j]
                    x = left+116+pitch*j
                    color = "#ebeff2" if "missing" in (a, b) else "#dbeaf0"
                    if "missing" not in (a, b) and (a == best) != (b == best):
                        color = RUST if a == best else JADE
                    if not count:
                        color = "#f5f7f9"
                    rect(x+2, y, pitch-4, 46, color)
                    fg = "#ffffff" if color in (RUST, JADE) else INK if count else "#778693"
                    text(x+pitch*.5, y+31, count, 22, fg, count > 0, "middle")
            joint = pairs["joint"]
            delta = f"{pairs['joint_gap']:+d}" if joint else "无配对"
            text(left+22, top+height-8, f"双方交付 {joint}/{n} 对", color=SUBTLE)
            text(left+449, top+height-8, f"账单合计差 {delta}", 18, INK, True, "end")
    text(40, 997, "账单合计差取流程组减事实组，正值代表多花。颜色只按当时最省的第一步划分。", color=SUBTLE)
    text(40, 1025, "主判据单独比较先付旧方案与先检查的配对。两档重复使用同一批历史。", 16, SUBTLE)
    return "\n".join(canvas+["</g>", "</svg>"])+"\n"


if __name__ == "__main__":
    data = [json.loads((ROOT/f).read_bytes()) for f in
            ("aggregates.json", "price-audit/summary.json", "two-prices/summary.json")]
    sys.stdout.buffer.write(draw(*data).encode("utf-8"))
