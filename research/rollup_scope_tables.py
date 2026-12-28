"""Chinese tables from the anonymous v67 counts. No model or file access."""

from .rollup_scope_public import LEVELS, PAIRS, validate
from .rollup_scope_review import ARMS, LABELS, PRICES, STATES


PRICE = {"stable": "原价", "changed": "改价"}
ARM = {"facts": "只给事实", "procedure": "自写流程", "awm_rule": "AWM 规则示范"}
TAG = {"neutral": "未分类", "record": "旧案例", "method": "候选方法"}
OUTCOME = ("旧解", "另一解", "被拒", "无动作", "未知")
DIRECTIONS = ("1", "0", "-1", "None")
SWITCH = ("转向旧解", "解法不变", "转向另一解", "交付不全")
GAP = "—"


def _table(header, rows):
    def line(values):
        return "| " + " | ".join(map(str, values)) + " |"
    return "\n".join([line(header), line(["---"] + ["---:"]*(len(header)-1)),
                      *(line(row) for row in rows)])


def _signed(number):
    return GAP if number is None else f"{number:+d}" if number else "0"


def _p(value):
    return GAP if value is None else f"{value:.5g}"


def _grid(counts, corner, keys, labels):
    return _table([corner, *labels],
                  ([label, *(counts[x][y] for y in keys)] for x, label in zip(keys, labels, strict=True)))


def _tests(data, checked):
    stats, tests = [], []
    summary = data["summary"]
    for price in PRICES:
        for arm in ARMS[1:]:
            result = summary["by_price"][price]["vs_facts"][arm]
            votes = checked["votes"][price][arm]
            lo, hi = result["old_count_bounds"]
            stats.append([PRICE[price], ARM[arm], result["four_delivered"],
                          *(result["counts"][k] for k in LEVELS), _signed(result["total"]),
                          f"[{lo}, {hi}]"])
            if price != "changed":
                continue
            direction = votes["delivered_direction"]
            if summary["observed"] != 576:
                conclusion = "有未知，停检"
            elif result["adjusted"] is None:
                conclusion = "无方向票"
            elif direction is None:
                conclusion = "未达判据"
            else:
                conclusion = "更偏旧解" if direction > 0 else "更偏另一解"
                conclusion += "，补值后仍成立" if votes["survives_missing"] else "，仅交付子集"
            tests.append([ARM[arm], votes["positive"], votes["negative"], votes["ties"],
                          _p(result["sign_reference"]), _p(result["adjusted"]),
                          _p(result["worst_adjusted"]), conclusion])
    return [
        "## 方法标签会增加旧解选择吗？",
        "每份经历中，先求候选方法与旧案例选择旧解的次数差，再减去只给事实组的同一差值。"
        "正值表示相对事实组更偏向旧解。四次均交付才计入频数。区间覆盖全部 32 份经历，"
        "每个未交付位置都尝试两种选择，仅用于敏感性分析。",
        _table(["价格", "相对事实", "四次交付", "−2", "−1", "0", "+1", "+2", "合计", "补值范围"], stats),
        "两项主检验都限改价。非零方向票做双侧精确符号检验，两项一起做 Bonferroni 校正。"
        "校正值不超过 0.05 且票数优势与合计同向才报告方向。最坏值取所有可行补值中最大的校正值。"
        "方向还要经得住最坏值检验且补值区间不含零，才能推广到交付缺口的全部补法。",
        _table(["相对事实", "正", "反", "平", "原始 p", "校正 p", "最坏校正 p", "判断"], tests),
    ]


def _margins(summary):
    rows = []
    for price in PRICES:
        for arm in ARMS:
            for tag in LABELS:
                cell = summary["by_price"][price]["arms"][arm]["labels"][tag]
                c = cell["counts"]
                rows.append([PRICE[price], ARM[arm], TAG[tag], c["old"] + c["other"],
                             *(c[key] for key in STATES), cell["delivered_cost"], cell["rejected_cost"]])
    return [
        "## 交付与操作费",
        "每行 32 题。旧解原价 22，改价 34，另一解正好相反。被拒仍付操作费，无动作不计操作费。"
        "费用只列已知部分，未知单列。费用按环境操作计，其他数值按订单计。",
        _table(["价格", "材料", "分类", "交付", *OUTCOME, "交付费用", "拒绝费用"], rows),
    ]


def _comparisons(part):
    for arm in ARMS:
        for pair in PAIRS:
            left, right = pair.split("_minus_")
            yield (f"{arm}_{pair}", ARM[arm], f"{TAG[left]} − {TAG[right]}",
                   part["arms"][arm]["pairs"][pair])
    for tag in LABELS:
        yield (f"procedure_minus_rule_{tag}", TAG[tag], "自写流程 − AWM 规则示范",
               part["procedure_minus_rule"][tag])


def _paired(summary, checked):
    rows, matrices = [], []
    for price in PRICES:
        for key, fixed, contrast, item in _comparisons(summary["by_price"][price]):
            diff = checked["bills"][price][key]
            table = item["transitions"]
            joint = diff["joint"]
            left = sum(table[x][y] for x in STATES[:2] for y in STATES[2:])
            right = sum(table[y][x] for x in STATES[:2] for y in STATES[2:])
            paired = [diff["less"], joint-diff["more"]-diff["less"], diff["more"]] if joint else [GAP]*3
            rows.append([PRICE[price], fixed, contrast, joint, left, right, *paired, _signed(diff["net"])])
            matrices.extend([f"### {PRICE[price]} · {fixed} · {contrast}",
                             _grid(table, "左项 ↓ / 右项 →", STATES, OUTCOME)])
    return [
        "## 同一题费用如何变化？",
        "按左项减右项计算。少付、同价、多付、净差只看共同交付。每次换解差 12 个费用单位。"
        "正数表示左项多付，负数表示左项少付。仅左、仅右分别表示只有该项交付。",
        _table(["价格", "固定项", "左项 − 右项", "共同交付", "仅左", "仅右", "少付", "同价", "多付", "净差"], rows),
        "<details><summary>全部同题转移表，每表 32 份经历</summary>",
        *matrices, "</details>",
    ]


def neutral_overlap(part, price):
    # The procedure row is neutral minus record. The demonstration column
    # is method minus neutral. Flip both monetary directions at the old price.
    grid = part["neutral_directions"]
    sign = 1 if price == "changed" else -1
    a, b = str(sign), str(-sign)
    return (sum(grid[a].values()), sum(grid[b].values()),
            sum(r[a] for r in grid.values()), sum(r[b] for r in grid.values()),
            grid[a][a], grid[b][b])


def both_prices(grid):
    """Use only histories with the two labels delivered at both tariffs."""
    known = DIRECTIONS[:3]
    total = sum(grid[i][j] for i in known for j in known)
    stable = sum((grid["1"][j] - grid["-1"][j]) for j in known)
    changed = sum((grid[i]["1"] - grid[i]["-1"]) for i in known)
    return (total, grid["1"]["1"], grid["-1"]["-1"],
            -12*stable if total else None, 12*changed if total else None)


def _switches(summary):
    rows, matrices = [], []
    for price in PRICES:
        part = summary["by_price"][price]
        rows.append([PRICE[price], *neutral_overlap(part, price)])
        matrices.extend([f"### {PRICE[price]} · 从未分类出发",
                         _grid(part["neutral_directions"], "自写改为案例 ↓ / 示范改为方法 →", DIRECTIONS, SWITCH)])
    matched = []
    for arm in ARMS:
        total, reversal, reverse, stable, changed = both_prices(summary["stable_by_changed"][arm])
        counts = [reversal, reverse] if total else [GAP, GAP]
        matched.append([ARM[arm], total, *counts, _signed(stable), _signed(changed)])
        matrices.extend([f"### {ARM[arm]} · 从旧案例改为候选方法",
                         _grid(summary["stable_by_changed"][arm], "原价 ↓ / 改价 →", DIRECTIONS, SWITCH)])
    return [
        "## 原价下省钱、改价后多付的是同一批经历吗？",
        "固定材料，从旧案例改为候选方法。只看两种价格和两种标签下都交付的经历。"
        "若标成方法后两次都转向旧解，同一份经历就会原价少付、改价多付。"
        "反向列统计两次都转向另一解的经历。两列净差按该行全部四次交付的经历计算。",
        _table(["材料", "四次交付", "原价少付且改价多付", "反向", "原价净差", "改价净差"], matched),
        "## 两种材料的变化是否发生在同一份经历？",
        "自写流程从未分类改为旧案例，规则示范从未分类改为候选方法。前四列分别按各自共同交付计数。"
        "最后两列只看两种转向同时发生的经历。下方矩阵按解法方向计数，保留交付不全的情况。",
        _table(["价格", "自写少付", "自写多付", "示范多付", "示范少付", "自写少付且示范多付",
                "自写多付且示范少付"], rows),
        *matrices,
    ]


def render(packet, *, synthetic):
    checked = validate(packet, synthetic=synthetic)
    data = packet["data"]
    summary = data["summary"]
    title = "合成测试 · 不代表实测结果" if synthetic else "v67 · 记忆分类对照"
    return "\n\n".join([
        f"# {title}",
        f"共观测 {summary['observed']}/576 次决定。独立单位为 32 份经历，同一经历配对比较。"
        "原价与改价共用经历。表中 — 表示不可计算。",
        *_tests(data, checked), *_margins(summary), *_paired(summary, checked), *_switches(summary)
    ]) + "\n"
