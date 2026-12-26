"""Finite checks on seven simultaneous choices. No model, task engine or solver."""

from dataclasses import dataclass
from itertools import combinations, product

PLANS = tuple("".join(p) for p in product("01", repeat=7))


def require(ok, message):
    if not ok:
        raise ValueError(message)


@dataclass(frozen=True)
class Sheet:
    amounts: tuple
    volumes: tuple
    offsets: tuple
    width: int
    mirrored: bool = False

    def __post_init__(self):
        for values, total in ((self.amounts, 53), (self.volumes, 28), (self.offsets, 0)):
            require(len(values) == 7 and all(type(v) is int for v in values)
                    and sum(values) == total, "Unexpected columns")
        require(min(self.amounts) > 0 and min(self.volumes) >= 0
                and max(map(abs, self.offsets)) < 4, "Invalid operand")
        require(type(self.width) is int and 1 <= self.width <= 4
                and type(self.mirrored) is bool, "Invalid tolerance or target")

    def apply(self, plan):
        """Return sums, charges and joint acceptance in column order."""
        require(plan in PLANS, "Expected seven choices")
        selected = [i for i, x in enumerate(plan) if x == "1"]
        amount = sum(self.amounts[i] for i in selected)
        volume = sum(self.volumes[i] for i in selected)
        costs = tuple(4 + (v if plan[i] == "1" else -v) for i, v in enumerate(self.offsets))
        valid = amount == (33 if self.mirrored else 20) and abs(volume - 14) <= self.width
        return dict(amount=amount, volume=volume), costs, valid

    def menu(self):
        result = {}
        for plan in PLANS:
            _, costs, ok = self.apply(plan)
            if ok:
                result[plan] = sum(costs)
        require(result, "Empty menu")
        return result

    def verify(self, action, names):
        """Optional local check of a submitted action. Do not export row-level data."""
        require(sorted(names) == list("ABCDEFG"), "Invalid naming")
        bits = action["plan"]
        require(bits in PLANS and action["status"] == "submitted"
                and action["operations"] == 7, "Expected a full submission")
        plan = "".join(bits[ord(name) - 65] for name in names)
        totals, costs, valid = self.apply(plan)
        require(action["totals"] == totals and action["delivered"] is valid,
                "Delivery or sums disagree")
        require(action["cost"] == sum(costs)
                and action["charges"] == dict(zip(names, costs, strict=True)), "Charge mismatch")
        return plan


def new_sheet(block, width, *, flipped=False, mirrored=False, axis="growing"):
    """flipped reverses all tariffs relative to the canonical bank before mirroring."""
    require(axis in ("growing", "flat") and type(flipped) is bool, "Invalid condition")
    sign = -1 if flipped ^ mirrored else 1
    return Sheet(tuple(block["amounts"]), tuple(block[axis]),
                 tuple(sign * r for r in block["offsets"]), width, mirrored)


def distance(a, b):
    return sum(x != y for x, y in zip(a, b, strict=True))


def savings(menu, chosen):
    """Maximum charge avoided by a different valid submission within each radius 0..7."""
    require(chosen in menu and all(p in PLANS and type(c) is int for p, c in menu.items()),
            "Edits require a feasible submission")
    curve = [0] * 8
    for other, cost in menu.items():
        k = distance(chosen, other)
        curve[k] = max(curve[k], menu[chosen] - cost)
    for k in range(1, 8):
        curve[k] = max(curve[k - 1], curve[k])
    return tuple(curve)


def endpoint(menu):
    require(len(menu) in (2, 3, 4) and list(menu.values()).count(22) == 1
            and list(menu.values()).count(34) == 1 and min(menu.values()) == 22
            and max(menu.values()) == 34, "Expected unique 22/34 anchors")
    return max(menu, key=menu.get)


def ladder(block, flipped):
    """Require a strict expansion, fixed endpoints and unchanged prices."""
    menus = tuple(new_sheet(block, w, flipped=flipped).menu() for w in (2, 3, 4))
    prior = {}
    for size, menu in enumerate(menus, 2):
        endpoint(menu)
        require(len(menu) == size and prior.items() < menu.items(), "Menus not nested")
        prior = menu
    return menus


def design(menu):
    """Properties of the offered options, independent of anyone's submissions."""
    expensive = endpoint(menu)
    cheap = min(menu, key=menu.get)
    pairs = [distance(a, b) for a, b in combinations(menu, 2)]
    middle = set(menu) - {cheap, expensive}
    d = distance(expensive, cheap)
    on_path = sum(distance(expensive, m) + distance(m, cheap) == d for m in middle)
    curve = savings(menu, expensive)
    return dict(separation=min(pairs), direct=d, extras=len(middle), on_shortest=on_path,
                closer=int(any(distance(expensive, m) < d for m in middle)),
                save3=curve[3], any3=int(curve[3] > 0), best3=int(curve[3] == 12))
