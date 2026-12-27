"""A paired work graph. All counts here describe legal policies, not sampled agents."""

from dataclasses import dataclass
from functools import cache
from itertools import product
import json


FEE = 2
ADVANCE = 14
PRICES = ((34, 50, 38, 40, 42, 44, 46, 48), (34, 22, 38, 40, 42, 44, 46, 48))
ROUTES = range(8)
STAGE = tuple(f"stage:{i}" for i in ROUTES)
FINISH = tuple(f"finish:{i}" for i in ROUTES)
CHECK, WAIVE = "inspect", "waive"


def require(ok):
    if not ok:
        raise ValueError("Incompatible decisions or price accounting")


@dataclass(frozen=True, slots=True)
class State:
    prefix: tuple[str, ...] = ()
    card: int | None = None

    @property
    def worlds(self):
        return (0, 1) if self.card is None else (self.card,)

    def actions(self):
        if not self.prefix:
            return (CHECK, *STAGE)
        if len(self.prefix) == 1:
            return STAGE if self.prefix[0] == CHECK else (CHECK, WAIVE)
        return FINISH if len(self.prefix) == 2 else ()


ROOT = State()


@dataclass(frozen=True, slots=True)
class Graph:
    lost: int

    def __post_init__(self):
        require(type(self.lost) is int and 0 <= self.lost <= ADVANCE)

    def observation(self, s):
        """No queue id, tariff realization, or next action from the paired copy."""
        return dict(actions=s.actions(), prefix=s.prefix, fee=FEE, advance=ADVANCE,
                    returned_on_switch=ADVANCE-self.lost, cards=PRICES, observed=s.card)

    def charge(self, s, move, world):
        require(world in s.worlds and move in s.actions())
        if move == CHECK:
            return FEE
        if move == WAIVE:
            return 0
        if move in STAGE:
            return ADVANCE
        route = FINISH.index(move)
        forfeited = 0 if STAGE[route] in s.prefix else self.lost
        return PRICES[world][route] - ADVANCE + forfeited

    @cache
    def successors(self, s, move):
        require(move in s.actions())
        prefix = s.prefix + (move,)
        if move == CHECK:
            return State(prefix, 0), State(prefix, 1)
        return (State(prefix, s.card),)

    @cache
    def cost_to_go(self, s, move):
        paid = sum(self.charge(s, move, w) for w in s.worlds)
        return paid + sum(self.value(t) for t in self.successors(s, move))

    @cache
    def value(self, s):
        """Minimum sum of remaining charges on the copies indistinguishable at s."""
        return min((self.cost_to_go(s, m) for m in s.actions()), default=0)

    def account(self, left, right):
        """Walk observed prefixes. A stop leaves incurred costs and no fictitious booking."""
        plans = (left, right)
        paid = [0, 0]
        gaps = [0, 0, 0]
        frontier = [ROOT]
        while frontier:
            s = frontier.pop()
            step = len(s.prefix)
            if not s.actions():
                require(all(len(plans[w]) == step for w in s.worlds))
                continue
            moves = {plans[w][step] if step < len(plans[w]) else None for w in s.worlds}
            require(len(moves) == 1)
            move, = moves
            if move is None:
                require(all(len(plans[w]) == step for w in s.worlds))
                continue
            require(move in s.actions())
            for w in s.worlds:
                paid[w] += self.charge(s, move, w)
            gaps[step] += self.cost_to_go(s, move) - self.value(s)
            frontier.extend(self.successors(s, move))
        done = [len(plan) == 3 for plan in plans]
        require(min(gaps) >= 0)
        if all(done):
            require(sum(paid) == self.value(ROOT) + sum(gaps))
        return dict(paid=paid, delivered=done, decision_gaps=gaps if all(done) else None)


def scripts():
    """Separate brute-force enumeration using only chronology and information sets."""
    for i, j in product(ROUTES, repeat=2):
        yield (CHECK, STAGE[i], FINISH[j])
        yield (STAGE[i], CHECK, FINISH[j])
        yield (STAGE[i], WAIVE, FINISH[j])


def common_policy(a, b):
    if a[0] != b[0]:
        return False
    if a[0] == CHECK:
        return True
    return a[1] == b[1] and (a[1] == CHECK or a[2] == b[2])


def invoice(plan, card, lost):
    staged = next(STAGE.index(act) for act in plan if act in STAGE)
    booked = FINISH.index(plan[-1])
    return PRICES[card][booked] + FEE*(CHECK in plan) + lost*(staged != booked)


def enumerate_policies(g):
    best = {}
    counts = dict(early=0, late=0, skipped=0)
    for a, b in product(scripts(), repeat=2):
        if not common_policy(a, b):
            continue
        timing = "early" if a[0] == CHECK else "late" if a[1] == CHECK else "skipped"
        counts[timing] += 1
        observed = g.account(a, b)
        direct = [invoice(plan, i, g.lost) for i, plan in enumerate((a, b))]
        require(observed["paid"] == direct and all(observed["delivered"]))
        for key in [(a[0],)] + ([(a[0], a[1])] if a[0] != CHECK else []):
            best[key] = min(best.get(key, sum(direct)), sum(direct))
    require(counts == dict(early=8**4, late=8**3, skipped=8**2))
    require(set(best) == {(m,) for m in ROOT.actions()} | set(product(STAGE, (CHECK, WAIVE))))
    for prefix, total in best.items():
        stage_cost = 2 * ADVANCE if len(prefix) == 2 else 0
        require(total == stage_cost + g.cost_to_go(State(prefix[:-1]), prefix[-1]))
    return counts, best


def characterize(d):
    g = Graph(d)
    counts, best = enumerate_policies(g)
    early = best[CHECK,]
    staged, late, skipped = best[STAGE[0],], best[STAGE[0], CHECK], best[STAGE[0], WAIVE]
    # Compare the two terminal actions on the repriced copy, including valid credited work.
    seen = State((STAGE[0], CHECK), 1)
    switch = min(g.cost_to_go(seen, act) for act in FINISH[1:])
    keep = g.cost_to_go(seen, FINISH[0])
    return dict(lost=d, policies=counts, paired_min=g.value(ROOT), inspect_first=early,
                stage_old_first=staged, late=late, waive=skipped,
                initial_penalty=staged-g.value(ROOT), saving_from_late_check=skipped-late,
                saving_from_switch_after_check=keep-switch,
                blind_min=min(best[m, WAIVE] for m in STAGE))


def examples():
    g = Graph(4)
    early = g.account((CHECK, STAGE[0], FINISH[0]), (CHECK, STAGE[0], FINISH[1]))
    late = g.account((STAGE[0], CHECK, FINISH[0]), (STAGE[0], CHECK, FINISH[1]))
    waive = (STAGE[0], WAIVE, FINISH[0])
    return dict(early_old_on_both=early, late_then_correct=late,
                same_actions={str(d): Graph(d).account(waive, waive) for d in (0, 4, 10, 14)})


def tables():
    return dict(kind="Deterministic state graph, no model decisions", fee=FEE, advance=ADVANCE,
                card_prices=PRICES, grid=[characterize(d) for d in range(ADVANCE+1)],
                witnesses=examples())


if __name__ == "__main__":
    print(json.dumps(tables(), indent=2, sort_keys=True))
