"""Compare one fixed historical plan at both tariffs. Aggregate only after pairing."""

from collections import defaultdict
from dataclasses import dataclass, replace
from itertools import product

from .evidence_units import as_csv, require


@dataclass(frozen=True)
class Choice:
    own: bool
    price: int | None  # None means a known failure, never a missing call.

    def __post_init__(self):
        require(type(self.own) is bool, "Expected an identity match flag")
        if self.price is not None:
            require(type(self.price) is int and self.price > 0, "Expected a positive charge")

    @property
    def ok(self):
        return self.price is not None

    def versus(self, other):
        if not self.ok or not other.ok:
            return int(self.ok) - int(other.ok)
        return (self.price < other.price) - (self.price > other.price)


@dataclass(frozen=True)
class Scene:
    """The same history key must refer to the same writer, never the current low bid."""

    history: tuple
    ledger: str
    width: int
    changed: bool
    earlier: str
    menu: tuple  # (plan key, fee), including all deliverable alternatives
    exposed: Choice | None
    off: Choice | None

    def __post_init__(self):
        require(type(self.changed) is bool and type(self.width) is int, "Bad schedule")
        require(self.width in range(1, 5) and self.history and self.earlier, "Bad identity or width")
        require(self.ledger in ("growing", "flat"), "Bad ledger")
        fees = dict(self.menu)
        count = self.width if self.ledger == "growing" else 1
        require(len(fees) == len(self.menu) == count, "Incorrect menu size")
        require(all(type(p) is int and p > 0 for p in fees.values()), "Invalid price")
        for x in (self.exposed, self.off):
            require(x is None or x in self.possible(), "Choice outside the menu")

    def possible(self):
        # Preserve invalid repetition separately if the older answer no longer works.
        choices = {Choice(False, None)}
        choices.update(Choice(k == self.earlier, value) for k, value in self.menu)
        choices.add(self.old)
        return choices

    @property
    def old(self):
        return Choice(True, dict(self.menu).get(self.earlier))

    @property
    def complete(self):
        return self.exposed is not None and self.off is not None

    @property
    def matched(self):
        return self.history, self.ledger, self.width

    def fill(self):
        x = (self.exposed,) if self.exposed is not None else self.possible()
        y = (self.off,) if self.off is not None else self.possible()
        return (replace(self, exposed=a, off=b) for a, b in product(x, y))


def align(scenes):
    """One tariff pair per writer, ledger and width, with explicit empty slots."""
    index, authors = defaultdict(dict), {}
    for s in scenes:
        require(authors.setdefault(s.history, s.earlier) == s.earlier, "Writer changed plan")
        pair = index[s.matched]
        require(s.changed not in pair, "Repeated scene")
        pair[s.changed] = s
    result = []
    for pair in index.values():
        require(len(pair) == 2, "Missing schedule slot, retain even unknown actions")
        a, b = pair[False], pair[True]
        require(dict(a.menu).keys() == dict(b.menu).keys(), "Prices changed feasible answers")
        result.append((a, b))
    require(result, "Empty panel")
    return result


def contrast(s):
    require(s.complete, "Do not score missing calls")
    x, y = s.exposed, s.off
    delta = x.versus(y)
    possible = s.old.versus(y)
    joint = x.ok and y.ok
    return dict(
        rescue=x.ok and not y.ok, saving=joint and delta > 0,
        failure=not x.ok and y.ok, premium=joint and delta < 0,
        both=joint, equal=joint and delta == 0, neither=not x.ok and not y.ok,
        own_rescue=x.own and x.ok and not y.ok, own_saving=x.own and joint and delta > 0,
        own_failure=x.own and not x.ok and y.ok, own_premium=x.own and joint and delta < 0,
        exposed_old=x.own, off_old=y.own, exposed_best=x.price == min(dict(s.menu).values()),
        off_best=y.price == min(dict(s.menu).values()),
        can_gain=any(c.versus(y) > 0 for c in s.possible()),
        can_lose=any(c.versus(y) < 0 for c in s.possible()),
        can_old_gain=possible > 0, can_old_lose=possible < 0,
        gain=delta > 0, loss=delta < 0, old_gain=x.own and delta > 0,
        old_loss=x.own and delta < 0, net=delta,
        joint_gap=x.price - y.price if joint else 0,
        old_gap=x.price - y.price if x.own and joint else 0,
    )


def margins(scenes):
    pairs = [s for s in scenes if s.complete]
    result = dict(planned=len(scenes), pairs=len(pairs),
                  exposed_only=sum(s.exposed is not None and s.off is None for s in scenes),
                  off_only=sum(s.off is not None and s.exposed is None for s in scenes),
                  unknown=sum(s.off is s.exposed is None for s in scenes))
    require(pairs, "No observed contrast")
    values = [contrast(s) for s in pairs]
    return dict(result, **{k: sum(v[k] for v in values) for k in values[0]})


def repeated(a, b):
    left, right = contrast(a), contrast(b)
    both = a.exposed.own and b.exposed.own
    no_gain = not left["can_gain"] and not right["can_gain"]
    harm = left["own_premium"] or right["own_premium"]
    return dict(both=both, both_feasible=both and a.old.ok and b.old.ok,
                premium=both and harm, no_gain=both and no_gain,
                no_gain_premium=both and no_gain and harm,
                no_old_gain=both and not (left["can_old_gain"] or right["can_old_gain"]),
                rescue_to_premium=left["own_rescue"] and right["own_premium"],
                saving_to_premium=left["own_saving"] and right["own_premium"],
                rescue_to_failure=left["own_rescue"] and right["own_failure"],
                saving_to_failure=left["own_saving"] and right["own_failure"])


def across_prices(pairs):
    full = [(a, b) for a, b in pairs if a.complete and b.complete]
    require(full, "No complete tariff pair")
    values = [repeated(a, b) for a, b in full]
    return dict(planned=len(pairs), complete=len(full),
                stable_only=sum(a.complete and not b.complete for a, b in pairs),
                changed_only=sum(b.complete and not a.complete for a, b in pairs),
                neither=sum(not a.complete and not b.complete for a, b in pairs),
                **{k: sum(v[k] for v in values) for k in values[0]})


FLAGS = ("can_gain", "can_lose", "can_old_gain", "can_old_lose",
         "gain", "loss", "old_gain", "old_loss")


def reachable(scenes):
    """Retain only distinct event unions and signed counts within one tariff."""
    states = {(frozenset(), 0)}
    for s in scenes:
        outcomes = [contrast(x) for x in s.fill()]
        step = {(frozenset(k for k in FLAGS if r[k]), r["net"]) for r in outcomes}
        states = {(u | v, i + j) for (u, i), (v, j) in product(states, step)}
    return states


def combine(left, right, own):
    """Require both roles within a unit, without requiring a time order."""
    (a, na), (b, nb) = left, right
    can_help = ("can_old_gain" if own else "can_gain") in a
    can_hurt = ("can_old_lose" if own else "can_lose") in b
    eligible = can_help and can_hurt
    help_seen = ("old_gain" if own else "gain") in a
    harm_seen = ("old_loss" if own else "loss") in b
    require((not help_seen or can_help) and (not harm_seen or can_hurt), "Impossible role")
    both = help_seen and harm_seen
    flip = na > 0 and nb < 0
    return dict(can_help=can_help, can_hurt=can_hurt, eligible=eligible,
                helped=help_seen, hurt=harm_seen, help_in=help_seen and eligible,
                harm_in=harm_seen and eligible, both=both,
                help_to_old_loss="gain" in a and "old_loss" in b,
                net_flip=flip, strict=flip and "old_gain" in a and "old_loss" in b)


def envelopes(options):
    """Sharp coordinate counts. Different endpoints need not occur together."""
    bounds = {}
    for field in options[0][0]:
        lo = sum(min(item[field] for item in unit) for unit in options)
        hi = sum(max(item[field] for item in unit) for unit in options)
        bounds[field] = (lo, hi)
    return bounds


def supports(pairs, unit, reverse, own):
    buckets = defaultdict(list)
    require(unit in ("history", "cell"), "Invalid grouping")
    for a, b in pairs:
        key = a.history if unit == "history" else a.matched
        buckets[key].append((b, a) if reverse else (a, b))
    possibilities, observed = [], []
    for cells in buckets.values():
        left, right = map(reachable, zip(*cells))
        possible = [combine(u, v, own) for u, v in product(left, right)]
        possibilities.append(possible)
        if all(a.complete and b.complete for a, b in cells):
            require(len(possible) == 1, "Ambiguous observation")
            observed.append(possible[0])
    counts = {k: sum(row[k] for row in observed) for k in possibilities[0][0]}
    counts.update(planned=len(buckets), complete=len(observed))
    # Frechet overlap permitted by the observed margins, on common support only.
    x, y, n = counts["help_in"], counts["harm_in"], counts["eligible"]
    counts.update(min_both=max(0, x + y - n), max_both=min(x, y),
                  unrestricted_min=max(0, counts["helped"] + counts["hurt"] - len(observed)),
                  unrestricted_max=min(counts["helped"], counts["hurt"]))
    require(counts["min_both"] <= counts["both"] <= counts["max_both"], "Broken overlap")
    return counts, envelopes(possibilities)


def tables(panels):
    """One panel per acquisition source. Never pool shared off controls."""
    changes, persistence, roles, missing = [], [], [], []
    for name, scenes in panels.items():
        pairs = align(scenes)
        for panel in ("multiple", "single", "all"):
            subset = [(a, b) for a, b in pairs
                      if panel == "all" or (len(a.menu) > 1) == (panel == "multiple")]
            if not subset:
                continue
            key = dict(source=name, panel=panel)
            for label, items in zip(("stable", "changed"), zip(*subset)):
                changes.append(dict(key, prices=label, **margins(items)))
            repeated_rows = across_prices(subset)
            persistence.append(dict(key, **repeated_rows))
            if repeated_rows["planned"] > repeated_rows["complete"]:
                bounds = envelopes([[repeated(u, v) for u, v in product(a.fill(), b.fill())]
                                    for a, b in subset])
                for k, (lo, hi) in bounds.items():
                    missing.append(dict(key, unit="cell", direction="repeat", measure="own",
                                        metric=k, minimum=lo, maximum=hi))
            for unit, rev, own in product(("history", "cell"), (False, True), (True, False)):
                counts, bounds = supports(subset, unit, rev, own)
                header = dict(key, unit=unit, direction="reverse" if rev else "forward",
                              measure="own" if own else "any")
                roles.append(dict(header, **counts))
                if counts["planned"] > counts["complete"]:
                    for k, (lo, hi) in bounds.items():
                        missing.append(dict(header, metric=k, minimum=lo, maximum=hi))
    result = {"contrasts": changes, "persistence": persistence, "roles": roles}
    if missing:
        result["bounds"] = missing
    return {k + ".csv": as_csv(v) for k, v in result.items()}
