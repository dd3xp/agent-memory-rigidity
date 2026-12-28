"""Cost bounds across an adjacent pair of v65 tasks, from public margins only.

Fix price and one cue. Compare the difference in charges between two memory
conditions when the remaining cue points at the costly vs the cheap solution.
No imputation, pairing by row number or assumption about missing deliveries.
"""

from .rollup_cue_invoice import PAIRS, PRICES
from .rollup_cue_public import verify_summary
from .rollup_cue_report import ARM, charges


# Which solution the *other* cue points at does not change across an edge.
FACES = (
    ("字母", "行号指低价", "neither_costly", "letter_costly"),
    ("字母", "行号指高价", "row_costly", "both_costly"),
    ("行号", "字母指低价", "neither_costly", "row_costly"),
    ("行号", "字母指高价", "letter_costly", "both_costly"),
)


def _observed(counts, total):
    values = []
    for sign, label in enumerate(("lower", "same", "higher"), -1):
        n = counts[label]
        if type(n) is not int or not 0 <= n <= total:
            raise ValueError("Invalid delivered count")
        values.extend([sign]*n)
    if len(values) > total:
        raise ValueError("Excess deliveries")
    return values


def support(cheap, costly, total=32):
    """Sharp bounds given just these two margins. Costs in units of 12."""
    if type(total) is not int or total < 1:
        raise ValueError("Empty population")
    x, y = (_observed(m, total) for m in (cheap, costly))
    limits = {}
    for n in range(max(0, len(x)+len(y)-total), min(len(x), len(y))+1):
        if not n:
            limits[n] = None
        else:
            limits[n] = (sum(y[:n])-sum(x[-n:]), sum(y[-n:])-sum(x[:n]))
    return limits


def _span(ends):
    a, b = ends
    return str(a) if a == b else f"{a} 至 {b}"


def _row(price, cue, held, bounds):
    terms = [v for v in bounds.values() if v is not None]
    span = _span((min(bounds), max(bounds)))
    fees = _span((12*min(t[0] for t in terms), 12*max(t[1] for t in terms))) if terms else "—"
    label = {"original": "原价", "repriced": "改价"}[price]
    return f"| {label} | {cue} | {held} | {span} | {fees} |"


def render(summary):
    verify_summary(summary)
    rows = [
        "# 只改一个线索，额外支出怎样变？", "",
        "每行固定价格和另一条线索，只让所测线索从指向低价解变成指向高价解。"
        "分别计算两端左组支出减右组支出，再用高价指向端减低价指向端。"
        "只计两端、两组都交付的经历。正值表示左组相对右组的支出增加。", "",
        "表中是匿名边际计数容许的总额范围，单位为环境费用。"
        "份数包含零时可能完全没有可比项，此时金额仅覆盖有可比项的情形。"
        "横线表示一定无可比项。区间端点不保证可在各行同时达到。", "",
    ]
    for left, right in PAIRS:
        data = charges(summary, left+"_vs_"+right)
        rows.extend([f"## {ARM[left]} 相对{ARM[right]}", "",
                     "| 价格 | 改动 | 保持 | 可比经历数 | 相对支出变化总额 |",
                     "|---|---|---|---:|---:|"])
        for p in PRICES:
            for cue, held, x, y in FACES:
                rows.append(_row(p, cue, held, support(data[x][p], data[y][p])))
        rows.append("")
    rows.append("同一经历出现在多行，各行不能视为独立样本。"
                "对照组也可能换解。字母仍与提交字段绑定。"
                "本表只作补充描述，区间由交付缺口和配对信息缺失决定，不能解释为置信区间。")
    return "\n".join(rows)+"\n"
