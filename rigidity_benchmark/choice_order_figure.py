"""Vector explanation of a fixed-policy, two-decision counterexample."""
from html import escape

from rigidity_benchmark.choice_order import board, derive


def draw():
    view = [x for x in derive()["records"] if x["changed"]]
    ink, muted = "#163448", "#415d6c"
    teal, rust, blue = "#007166", "#ba481e", "#34579c"
    g = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 746" width="1000" height="746" '
        'role="img" aria-labelledby="title desc">',
        '<title id="title">低价方案分散到更多行，首步差额就会反向</title>',
        '<desc id="desc">每张表都有 81 个配方，8 个报价 22。重复旧配方始终比固定的部分复用省 8。'
        '先选行时，首步损失之差从负 5.5 变为正 12。先选列时差额恒为零。</desc>',
        '<rect width="1000" height="746" fill="#fbfcfd"/>',
        '<g font-family="Microsoft YaHei, Noto Sans CJK SC, PingFang SC, sans-serif">',
    ]

    def rect(x, y, a, b, color):
        g.append(f'<rect x="{x}" y="{y}" width="{a}" height="{b}" rx="2" fill="{color}"/>')

    def text(x, y, v, size=17, color=ink, weight=400, align="start"):
        g.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{align}" '
                 f'fill="{color}" font-weight="{weight}">{escape(str(v))}</text>')

    text(43, 50, "解法数、报价分布与两组选择都不变，首步差额仍会反向", 28, weight=700)
    text(43, 85, "合成反例  ·  每格一条路线，先选行再选列。两组分别固定选择深蓝格和八个橙格。", 17, muted)
    for x, color, label in [(44, blue, "整套沿用 34"), (260, rust, "沿用一半 42"),
                             (480, teal, "更便宜 22"), (700, "#cfdae0", "其余 42")]:
        rect(x, 110, 16, 16, color)
        text(x+25, 124, label, 16)
    for q, row in enumerate(view):
        mid = 152 + q*232
        table = board(row["k"], True)
        for (i, j), price in table.items():
            fill = blue if price == 34 else rust if j == 0 else teal if price == 22 else "#dce4ea"
            rect(mid-89+20*j, 155+20*i, 17, 17, fill)
        text(mid, 362, f'{row["k"]} 行有低价', 18, ink, 650, "middle")

    text(43, 419, "整套沿用 减 沿用一半", 21, weight=700)
    for x, label, color in [(420, "首步损失差", rust), (595, "最后账单差", blue),
                             (770, "先选列的首步差", muted)]:
        rect(x, 407, 20, 4, color)
        text(x+26, 416, label, 16, color)

    def line(series, color, dash):
        points = " ".join(f"{152+232*i},{590-9*v}" for i,v in enumerate(series))
        g.append(f'<polyline fill="none" stroke="{color}" stroke-width="3" '
                 f'stroke-dasharray="{dash}" points="{points}"/>')
        for i,v in enumerate(series):
            x, y = 152+232*i, 590-9*v
            g.append(f'<circle cx="{x}" cy="{y}" r="5" fill="{color}"/>')
            if color == muted:
                if not i:
                    text(98, y+6, "0", 18, color, 700, "middle")
                continue
            offset = 25 if color == blue or -4 <= v < 0 else -14
            text(x, y+offset, f"{v:+g}", 18, color, 700, "middle")

    for order, field, color, dash in (("column", "first", muted, "3,5"),
                                       ("row", "bill", blue, "9,4"), ("row", "first", rust, "none")):
        values = [r[order]["repeat_minus_partial"][field]/8 for r in view]
        line(values, color, dash)
    text(500, 717, "每个数是八组固定配方的平均差。正值表示整套沿用损失更大。没有模型参与。", 17,
         muted, align="middle")
    return "\n".join(g+["</g>", "</svg>"])+"\n"


if __name__ == "__main__":
    import sys
    sys.stdout.buffer.write(draw().encode("utf-8"))
