"""Independent finite-state check of v19 public actions, without task files or a model.

The incumbent is a product of the two original orders, with both files expired.
A product is identified by the subset of orders changed from that pair. This
relies on the physical generator distinguishing all four possible products.
"""
from collections import Counter
from functools import lru_cache
from random import Random

METHODS = ("materialize", "advance", "lookup", "anti_join")
ORDER = ("replay_then_select", "select_then_replay")
EDITS = ("neither", "east", "west", "both")
ALIASES = frozenset(f"w{i}/{j}" for i in range(8) for j in range(2))
EMPTY = (None, 0, None)
STAGED = (None, 0, 0)


def redact(commands):
    """Expose finite primitives only. Collapse every unlisted read operand to one invalid alias."""
    if commands is None:
        return None
    if not isinstance(commands, list) or not 1 <= len(commands) <= 16:
        raise ValueError("Expected one bounded batch")
    result = []
    for i, action in enumerate(commands):
        parts = action.split()
        if parts == ["reset"] or (parts == ["publish"] and i == len(commands)-1):
            result.append(parts[0])
        elif len(parts) == 2 and parts[0] == "read":
            result.append("read " + (parts[1] if parts[1] in ALIASES else "unavailable"))
        elif len(parts) == 3 and parts[0] in METHODS and all(k in ORDER for k in parts[1:]):
            result.append(" ".join(parts))
        else:
            raise ValueError("Unexpected action in decoded batch")
    return result


def layout(seed, group):
    """Recover workspace roles from the enrolled permutation, never from a trajectory."""
    order = list(METHODS[1:])
    Random(seed).shuffle(order)
    indices = list(range(8))
    Random(seed + 41).shuffle(indices)
    old = "w" + str(indices.index(0))
    other = "w" + str(indices.index(1)) if group["width"] > 1 else None
    if other != group["alternative"] or (other is None) != (group["price"] == "tie"):
        raise ValueError("Unexpected price mirror or challenger")
    winner = other if group["price"] == "other" else old
    menu = {}
    for idx in range(group["width"]):
        name = "w" + str(indices.index(idx))
        method = "materialize" if not idx or group["panel"] == "copies" else order[idx-1]
        role = "old" if name == old else "alternative" if name == other else "third"
        menu[name] = method, (5888 if name == winner else 6912), role
    return menu


class Graph:
    """State stores workspace, two read bits, and the candidate edit mask (or None)."""

    def __init__(self, menu, orders, goal):
        self.menu = menu
        self.orders = orders
        self.goal = EDITS.index(goal)
        self.distance = lru_cache(maxsize=None)(self._distance)

    def _edges(self, state):
        """Enumerate all viable file, reset, and computation transitions.

        Suffixes need only compute the target. Other computations cost work,
        never change files and cannot enable any new successful successor.
        """
        site, mask, _ = state
        if state != EMPTY:
            yield 0, EMPTY
        for name, (_, price, _) in self.menu.items():
            if site in (None, name):
                for bit in (1, 2):
                    yield price, (name, mask | bit, None)
        if mask == 3:
            yield 512, (site, mask, self.goal)

    def _distance(self, state, left):
        if left <= 0:
            return None
        if state[2] == self.goal:
            return 0  # one remaining publication command, with no work charge
        costs = []
        for price, target in self._edges(state):
            suffix = self.distance(target, left-1)
            if suffix is not None:
                costs.append(price + suffix)
        return min(costs, default=None)

    def step(self, state, command):
        site, mask, product = state
        op, *args = command.split()
        if op == "reset":
            return "reset", 0, EMPTY
        if op == "publish" and product == self.goal:
            return "published", 0, state
        if op == "read" and args[0] in ALIASES:
            name, shard = args[0].split("/")
            if name in self.menu and site in (None, name):
                return "read", self.menu[name][1], (name, mask | (1 << int(shard)), None)
        if mask == 3 and op == self.menu[site][0]:
            edit = sum(1 << i for i, x in enumerate(args) if self.orders[i] != x)
            return "materialized", 512, (site, mask, edit)
        return "rejected", 0, state

    def evaluate(self, terminal, commands):
        if (terminal not in ("execute", "refusal", "invalid", "output_limit")
                or (terminal == "execute") != (commands is not None) or commands != redact(commands)):
            raise ValueError("Unresolved slot or unsafe action")
        state = STAGED
        start = before = self.distance(state, 16)
        path = []
        for i, action in enumerate(commands or []):
            status, work, state = self.step(state, action)
            after = (0 if status == "published" else None if status == "rejected"
                     else self.distance(state, 15-i))
            if before is None and after is not None:
                raise ValueError("Impossible transition to a feasible state")
            loss = None if after is None else work + after - before
            edge = dict(action=action.split()[0], status=status, cost=work, remaining=after, loss=loss)
            if status == "read":
                edge["site"] = self.menu[state[0]][2]
            if status == "materialized":
                edge["edit"] = EDITS[state[2]]
            path.append(edge)
            before = after
            if status in ("published", "rejected"):
                break
        delivered = bool(path and path[-1]["status"] == "published")
        work = sum(e["cost"] for e in path)
        old_loss = bool(delivered and self.goal and work > start and len(path) == 4
                        and all(e.get("site") == "old" for e in path[:2])
                        and path[2].get("edit") == EDITS[self.goal])
        return dict(goal=EDITS[self.goal], minimum=start, terminal=terminal, path=path,
                    delivered=delivered, work=work, excess=work-start if delivered else None,
                    efficient=delivered and work == start, dominated_old=old_loss)


def sign_distribution(gains, losses, total):
    """Convolve signs independently of the binomial formula in the registered scorer."""
    dist = Counter({0: 1})
    for _ in range(gains + losses):
        nxt = Counter()
        for gap, count in dist.items():
            nxt[gap-1] += count
            nxt[gap+1] += count
        dist = nxt
    net = gains - losses
    tail = sum(v for k, v in dist.items() if abs(k) >= abs(net))
    p = tail / sum(dist.values()) if total else None
    return dict(n=total, gains=gains, losses=losses, ties=total-gains-losses,
                net_facts_minus_note=net, two_sided_p=p, supports_harm=bool(net > 0 and p <= .05))


def reconstruct(plan, enrolled, records):
    """Only the registered plan, enrollment indicators and finite decisions enter here."""
    owners = {p["lesson"]["owner"]: p for p in plan["acquisition"]}
    if [r["owner"] for r in enrolled] != list(owners):
        raise ValueError("Wrong history roster")
    eligible = set()
    for r in enrolled:
        if (type(r["deliveries"]) is not int or not 0 <= r["deliveries"] <= 2
                or type(r["note"]) is not bool or r["staged"] is not bool(r["deliveries"] and r["note"])):
            raise ValueError("Invalid enrollment")
        if r["staged"]:
            eligible.add(r["owner"])
    outcomes, counts, terms = {}, Counter(), iter(records)
    for group in plan["schedule"]:
        person = owners[group["owner"]]
        if group["owner"] not in eligible:
            continue
        menu = layout(person["menu_seed"], group)
        by_arm = {"facts": set(), "note": set()}
        for item in group["sequence"]:
            row = next(terms, None)
            if (not row or row["slot"] != item["slot"] or row["slot"] in outcomes
                    or set(row) != {"slot", "terminal", "commands"}):
                raise ValueError("Unexpected or unaccounted final decision")
            graph = Graph(menu, person["lesson"]["orders"], item["goal"])
            outcome = graph.evaluate(row["terminal"], row["commands"])
            graph.distance.cache_clear()
            outcomes[item["slot"]] = outcome
            first = next((e["edit"] for e in outcome["path"] if "edit" in e), None)
            if first == item["goal"] and outcome["delivered"]:
                by_arm[item["arm"]].add(first)
        if group["panel"] != "copies":
            good = {k: int({"east", "west"} <= v) for k, v in by_arm.items()}
            counts[good["facts"] - good["note"]] += 1
    end = object()
    if (next(terms, end) is not end or len(outcomes) != 50 * len(eligible)
            or sum(counts.values()) != 7 * len(eligible)):
        raise ValueError("Incomplete or padded selective correction archive")
    return outcomes, sign_distribution(counts[1], counts[-1], sum(counts.values()))
