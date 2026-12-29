"""Chinese v68 tables from a validated public packet. No input/output or live calls."""
from itertools import product

from .rollup_context_public import validate
from .rollup_context_review import ARMS, BETWEEN, FOUR, LAYOUTS, MOVES, PRICES, STARTS, STATES
from .rollup_scope_tables import (DIRECTIONS, GAP, OUTCOME, PRICE, SWITCH, _grid, _p,
                                  _signed, _table)


ARM = {"facts": "空材料", "procedure": "自写流程", "awm_rule": "示范动作"}
LAYOUT = {"compact": "无副本", "early": "在前", "near": "在旁"}
MOVE = {"compact": "增加副本", "early": "移动副本"}


def _conclusion(summary, audit, effect):
    votes = audit["votes"]
    direction = votes["delivered_direction"]
    if summary["observed"] != 576:
        return "有未知，停检"
    if not effect["four_delivered"]:
        return "无四次交付"
    if effect["adjusted"] is None:
        return "无方向票"
    if direction is None:
        return "未达判据"
    if direction < 0:
        result = "差值增加"
    elif audit["procedure_saving_on_four"]:
        result = "自写相对省钱"
    else:
        result = "差值减小，未满足节省判据"
    if not audit["missing"]:
        return result
    return result + ("，补齐后方向不变" if votes["survives_missing"] else "，仅交付子集")


def _primary(summary, checked):
    scores, tests, sources = [], [], []
    for price, start in product(("changed", "stable"), STARTS):
        result = summary["by_price"][price]["gaps"][start]
        audit = checked[price][start]
        votes, effect = audit["votes"], result["effect"]
        saved = audit["net_saved"]
        lo, hi = effect["old_count_bounds"]
        scores.append([PRICE[price], MOVE[start], effect["four_delivered"],
                       *(effect["counts"][str(k)] for k in range(-2, 3)), _signed(effect["total"]),
                       f"[{lo}, {hi}]", *(_signed(saved[a]) for a in FOUR)])
        if price != "changed":
            continue
        tests.append([MOVE[start], votes["positive"], votes["negative"], votes["ties"],
                      _p(effect["sign_reference"]), _p(effect["adjusted"]), _p(effect["worst_adjusted"]),
                      _conclusion(summary, audit, effect)])
        for key, orientation in (("positive", "正"), ("negative", "反")):
            bins = audit[key]
            sources.append([MOVE[start], orientation, bins["procedure_only"], bins["demo_only"],
                            bins["both"], sum(bins.values())])
    return [
        "## 改价后，哪组真正省了钱？",
        "增加副本比较无副本与在旁，移动副本比较在前与在旁。每份经历计算起点到在旁时，"
        "自写组旧解减少量减示范动作组旧解减少量。每项只用这两组前后都交付的经历。"
        "校正后 p 不超过 0.05 且净票与合计同向才判方向。自写相对省钱还要求自写净省、示范动作没有多花。",
        _table(["改价对照", "正", "反", "平", "双侧 p", "校正 p", "最坏校正 p", "判断"], tests),
        "两项主检验采用双侧精确符号检验和 Bonferroni 校正。区间给出缺口各自补为任一解的合计范围。"
        "最坏值是所有补法中最大的校正值。补齐只检验方向。下表的净省按起点费用减在旁费用计，"
        "只列四次交付子集，原价作为描述性对照。",
        _table(["价格", "对照", "四次交付", "−2", "−1", "0", "+1", "+2", "合计", "补值范围",
                "自写净省", "动作净省"], scores),
        "正票可能来自自写省钱、示范动作多花，或两者同时发生。反票方向相反。两组都少花相同金额或都多花相同金额属于平票。"
        "两组反向换解时，每份经历仍只计一票，差值绝对值为 2。",
        _table(["改价对照", "方向", "仅自写换解", "仅动作换解", "两组反向换解", "票数"], sources),
    ]


def _margins(summary):
    rows = []
    for price, arm, tag in product(PRICES, ARMS, LAYOUTS):
        cell = summary["by_price"][price]["arms"][arm]["layouts"][tag]
        c = cell["counts"]
        low = c["old" if price == "stable" else "other"]
        rows.append([PRICE[price], ARM[arm], LAYOUT[tag], c["old"]+c["other"], low,
                     *(c[k] for k in STATES), cell["delivered_cost"], cell["rejected_cost"]])
    return [
        "## 每组的交付与费用",
        "每行分配 32 单。原价时旧解花 22，另一解花 34。改价时两者互换。被拒的提交仍须付费。"
        "只列已知的环境操作费，无动作不计操作费。若空材料也出现同向变化，需考虑布局对各组的共同影响。",
        _table(["价格", "材料", "布局", "交付", "最低价", *OUTCOME, "交付费", "拒绝费"], rows),
    ]


def _comparisons(part):
    for a, (l, r) in product(ARMS, MOVES):
        yield ARM[a], LAYOUT[l], LAYOUT[r], part["arms"][a]["moves"][l+"_minus_"+r]
    for tag, (a, b) in product(LAYOUTS, BETWEEN):
        yield LAYOUT[tag], ARM[a], ARM[b], part["contrasts"][tag][a+"_minus_"+b]


def _pairs(summary):
    rows, matrices = [], []
    for price in PRICES:
        for fixed, left, right, item in _comparisons(summary["by_price"][price]):
            table = item["transitions"]
            more, less = item["left_only_old"], item["right_only_old"]
            if price == "stable":
                more, less = less, more
            n = item["joint"]
            just_left = sum(table[x][y] for x in STATES[:2] for y in STATES[2:])
            just_right = sum(table[y][x] for x in STATES[:2] for y in STATES[2:])
            label = f"{left} − {right}"
            rows.append([PRICE[price], fixed, label, n, just_left, just_right,
                         *([less, n-more-less, more] if n else [GAP]*3), _signed(item["left_extra_cost"])])
            matrices.extend([f"### {PRICE[price]} · {fixed} · {label}",
                             _grid(table, "左项 ↓ / 右项 →", STATES, OUTCOME)])
    return [
        "## 两两配对",
        "同题按左项减右项。负数表示左项更省，正数表示左项更贵。费用只比较共同交付的两份答卷。"
        "仅左、仅右表示单方交付。此处分母可大于主检验的四次交付数。",
        _table(["价格", "固定", "比较", "共同交付", "仅左", "仅右", "左少付", "同价", "左多付", "净差"], rows),
        "<details><summary>展开同题转移表</summary>", *matrices, "</details>",
    ]


def retained_bounds(grid, stable_pair):
    """Tight using just one material's two-price grid and stable transition margins."""
    table = stable_pair["transitions"]
    old = table["old"]["old"]
    other = table["other"]["other"]
    if sum(grid["0"].values()) != old + other:
        raise ValueError("Stable ties do not match")
    corrected = grid["0"]["-1"]
    return max(0, corrected-other), min(old, corrected)


def _cross(summary):
    rows, matrices = [], []
    for arm, start in product(ARMS, STARTS):
        grid = summary["stable_by_changed"][arm][start]
        pairs = summary["by_price"]["stable"]["arms"][arm]["moves"]
        lo, hi = retained_bounds(grid, pairs[start+"_minus_near"])
        joint = sum(grid[i][j] for i, j in product(DIRECTIONS[:3], repeat=2))
        # The stored grid is near minus start, in old-choice indicators.
        # Savings are the opposite currency directions at the two prices.
        stable = sum(grid["1"][j]-grid["-1"][j] for j in DIRECTIONS[:3])
        changed = sum(grid[i]["-1"]-grid[i]["1"] for i in DIRECTIONS[:3])
        savings = [_signed(12*k) for k in (stable, changed)] if joint else [GAP]*2
        rows.append([ARM[arm], MOVE[start], joint, grid["1"]["-1"], grid["-1"]["1"],
                     grid["-1"]["-1"], grid["1"]["1"], f"[{lo}, {hi}]", *savings])
        matrices.extend([f"### {ARM[arm]} · {MOVE[start]}",
                         _grid(grid, "原价 ↓ / 改价 →", DIRECTIONS, SWITCH)])
    return [
        "## 改价更省时，原价会不会吃亏？",
        "这里的四次交付要求同一材料在两种价格下的起点与在旁都交付。净省仍按起点减在旁。"
        "两价都省要求原价改用旧解、改价改用另一解。原贵改省和原省改贵记录两种相反的权衡。",
        _table(["材料", "对照", "四次交付", "两价都省", "两价都贵", "原贵改省", "原省改贵",
                "原价守优且改价省", "原价净省", "改价净省"], rows),
        "原价守优要求原价两次均花 22。单看不换解也可能是两次都花 34。区间使用本行的跨价矩阵和"
        "原价两两表，给出两者能约束的最小和最大重合数，未额外假定哪几份经历重合。",
        "<details><summary>展开同一材料的跨价换解表</summary>", *matrices, "</details>",
    ]


def render(packet, *, synthetic):
    checked = validate(packet, synthetic=synthetic)
    summary = packet["data"]["summary"]
    title = "合成测试 · 不代表实测结果" if synthetic else "v68 · 旧订单副本的摆放"
    return "\n\n".join([
        "# " + title,
        f"观测 {summary['observed']}/576 次决定，来自 32 份经历。各表重复使用同一批经历。"
        "空材料组也能看到旧题事实。示范动作只取自 AWM 规则示范的工具调用。表中 — 表示不可计算。",
        *_primary(summary, checked), *_margins(summary), *_cross(summary), *_pairs(summary)
    ]) + "\n"
