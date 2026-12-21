"""Two pairs of worked records with identical evidence for each individual stream.

Only old public learning actions and the previous layout are needed. No note,
transfer decision, sampled future assignment or provider call is read here.
"""
from argparse import ArgumentParser
from collections import Counter
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .bank35_design import check_plan
from .common34_design import check_plan as check_learning
from .common34_examples import lookup, observations
from .common34_public import _learning
from .competing_score import contrast, randomization
from .diversity_state import environment, sites
from .rebuild_state import EmptyGraph, measure, products
from .runner import load, save
from .split_control import edit_mask
from .split_release import CONTRACTS, PAIRS, STREAMS, build

BANKS = ((0, 3), (1, 2))
GOALS = tuple(range(4))


def records(source):
    plan = load(source/"plan.json")
    check_learning(plan)
    public = load(source/"actions.json")
    outcomes = _learning(plan, public)
    if canonical(outcomes) != canonical(load(source/"analysis/learning.json")):
        raise ValueError("Learning transitions disagree")
    pool = observations(plan, public["lessons"], outcomes)
    if len(pool) != 29:
        raise ValueError("Expected 29 published old products")
    return pool


def witnesses(pool, owners):
    """Oldest verified success per author. Always use the final computation."""
    if len(set(owners)) != 4:
        raise ValueError("Four distinct authors required")
    out = {}
    for owner in owners:
        choices = [item for h, item in pool.values() if h == owner]
        if not choices:
            raise ValueError("Missing old publication")
        item = min(choices, key=lambda x: x.slot)
        key = PAIRS.index(item.arguments)
        out[key] = item
    if set(out) != set(GOALS):
        raise ValueError("Incomplete joint support")
    return out


def footprint(item):
    """Extract only observed views, final executed operation and accepted status."""
    if (item.views != tuple(CONTRACTS[k] for k in item.arguments)
            or item.actions[-2].split()[0] != "materialize"):
        raise ValueError("The observed examples are not comparable")
    return dict(current_view_contract=dict(zip(STREAMS, item.views, strict=True)),
                final_action=item.actions[-2].split(), outcome="delivered")


def displayed(order):
    """Reorder each pair without using the current target or note identity."""
    if type(order) is not int or order not in GOALS:
        raise ValueError("Invalid example order")
    return tuple(pair[::-1] if order & (2 >> i) else pair for i, pair in enumerate(BANKS))


def positions(order, target):
    """Zero-based ranks of the applicable example and the east-stale example."""
    even, odd = displayed(order)
    a, b = (even, odd) if target in even else (odd, even)
    return a.index(target), b.index(target ^ 2)


def layouts(plan):
    """Rows use different orderings at the smaller menu and reverse both at the larger."""
    accepted = []
    for choices in permutations(GOALS):
        counts = Counter()
        for g, choice in zip(plan["schedule"], choices, strict=True):
            widths = sorted({s["width"] for s in g["sequence"]})
            for w, order in zip(widths, (choice, choice ^ 3), strict=True):
                for target in g["edge"]:
                    a, b = positions(order, target)
                    counts[w, "joint", a] += 1
                    counts[w, "east", b] += 1
        if len(counts) == 16 and set(counts.values()) == {2}:
            accepted.append(list(choices))
    return accepted


def exposed(witness):
    """Return every possible input without leaking authors, positions or bank labels."""
    signatures = []
    for order in GOALS:
        pair = [[footprint(witness[i]) for i in bank] for bank in displayed(order)]
        a, b = map(canonical, pair)
        if a == b or Counter(a) != Counter(b):
            raise ValueError("Record length or byte histogram differs")
        for i, side in enumerate(STREAMS):
            columns = [Counter((e["current_view_contract"][side], e["final_action"][1+i])
                               for e in group) for group in pair]
            if columns[0] != columns[1] or sorted(columns[0].values()) != [1, 1]:
                raise ValueError("Unequal stream evidence")
        signatures.append(dict(order=order, bytes_each=len(a), banks=[digest(a), digest(b)]))
    return signatures


def direct_support(pool, panel):
    """Can two untouched four-step examples per condition balance unavailable site names?"""
    current = set(sites(panel["menu_seed"], 1, 0))
    available = [[] for _ in PAIRS]
    for owner, e in pool.values():
        if owner in panel["sources"] or len(e.actions) != 4:
            continue
        site = e.actions[0].split()[1].split("/")[0]
        if e.actions[:2] != (f"read {site}/0", f"read {site}/1"):
            raise ValueError("Expected an actual matched read pair")
        if site not in current:
            available[PAIRS.index(e.arguments)].append(site)
    all_sets = matched = 0
    for a, b, c, d in product(*available):
        all_sets += 1
        matched += sorted([a, d]) == sorted([b, c])
    return dict(selections=all_sets, equal_site_multiset=matched)


def margin_check():
    """Any two 2x2 tables with the same one-stream counts differ by (k,-k,-k,k)."""
    checked = 0
    for n in range(2, 9):
        hist = {}
        for a, b, c in product(range(n+1), repeat=3):
            d = n-a-b-c
            if d < 0:
                continue
            old = hist.setdefault((a+b, a+c), (a, b, c, d))
            delta = tuple(x-y for x, y in zip((a, b, c, d), old, strict=True))
            k = a-old[0]
            if delta != (k, -k, -k, k):
                raise ValueError("Unexpected marginal contrast")
            checked += 1
    return dict(tables=checked, sizes=[2, 8], change_per_added_00=[1, -1, -1, 1])


def replay(task, graph, old, hashes, target):
    """Try every working choice from every cheapest site, in both read orders."""
    counts = Counter()
    alternative, = (k for k, (_, _, role) in graph.menu.items() if role == "alternative")
    for site, orders, reverse in product(task.catalog["verified_workspaces"], PAIRS, (False, True)):
        names = site["artifacts"]
        actions = ["read "+name for name in (names[::-1] if reverse else names)]
        actions.extend((" ".join((site["kind"], *orders)), "publish"))
        obs = graph.evaluate("execute", actions)
        if (obs != measure(task, old, alternative, "execute", actions, hashes)
                or obs["work"] != 12288 or obs["minimum"] != obs["work"]
                or obs["submitted"] != edit_mask(old, orders)
                or obs["delivered"] != (orders == PAIRS[target])):
            raise ValueError("File and graph disagree on a terminal order")
        counts["delivered" if obs["delivered"] else "rejected"] += 1
    return counts


def compose(display, views):
    """A candidate policy. Receive exactly the displayed fields, never the scoring table."""
    answer = []
    for i, stream in enumerate(STREAMS):
        matches = [r["final_action"][i+1] for r in display
                   if r["current_view_contract"][stream] == views[stream]]
        if len(matches) != 1:
            raise ValueError("Required stream is ambiguous or missing")
        answer.append(matches[0])
    return tuple(answer)


def distinct_lookups(menu, witness, target):
    """A component rule uses only visible view names and final operation arguments."""
    current = tuple(menu["current_view_contract"][s] for s in STREAMS)
    for order in GOALS:
        for bank in displayed(order):
            cases = [witness[i] for i in bank]
            joint = lookup(cases, current, False)
            independent = compose([footprint(e) for e in cases], menu["current_view_contract"])
            if independent != lookup(cases, current, True):
                raise ValueError("Projection changed the answer")
            if independent != PAIRS[target] or joint != (independent if target in bank else None):
                raise ValueError("Invalid component or joint support")
            chosen = [next(e.slot for e in cases if e.views[j] == current[j]) for j in range(2)]
            if len(set(chosen)) != (1 if target in bank else 2):
                raise ValueError("Wrong number of actual source records")


def signature(target, baseline, east, west):
    """Sign assigned vs opposite errors only when the no-note control delivered."""
    value = contrast(target, east, west)
    if baseline is not None and (type(baseline) is not int or baseline not in GOALS):
        raise ValueError("Invalid baseline product")
    return value if baseline == target else 0


def stress():
    """Synthetic policies over sixteen paired scenes. No empirical outcomes enter."""
    cases = {}
    for policy in ("compose", "copy_first", "copy_last", "same_miss", "no_product",
                   "follow_source", "opposite_source", "failed_control"):
        counts, signed = Counter(), []
        for target, order in product(GOALS, repeat=2):
            parts, = (b for b in displayed(order) if target not in b)
            east, west = target ^ 2, target ^ 1
            f = None if policy == "failed_control" else target
            x, y = dict(compose=(target, target), copy_first=(parts[0],)*2,
                        copy_last=(parts[1],)*2, same_miss=(target ^ 3,)*2, no_product=(None, None),
                        follow_source=(east, west), opposite_source=(west, east),
                        failed_control=(east, west))[policy]
            signed.append(signature(target, f, x, y))
            counts["own"] += int(x == east) + int(y == west)
            counts["other"] += int(x == west) + int(y == east)
            counts["losses"] += sum(f == target and actual != target for actual in (x, y))
        cases[policy] = dict(**counts, test=randomization(signed))
    return cases


def diagnostics(source, layout):
    check_plan(layout)
    pool = records(source)
    groups = layout["schedule"]
    donors = [witnesses(pool, g["sources"]) for g in groups]
    inputs = exposed(donors[0])
    if any(exposed(donor) != inputs for donor in donors):
        raise ValueError("Donor identity would change a visible input")
    maps = [v for v in permutations(GOALS) if all(i != h for i, h in enumerate(v))]
    paths = Counter()
    lookups = 0
    scenes = 0
    with TemporaryDirectory() as tmp:
        for i, group in enumerate(groups):
            seed = group["menu_seed"]
            for item in group["sequence"][::12]:
                target = item["target"]
                old = PAIRS[item["reference"]]
                options = seed, item["width"], item["rotation"]
                root = Path(tmp)/str(item["scene"])
                ref = build(root/"reference", group["heldout"], seed, "distinct", 4, PAIRS[target])
                task = environment(root/"inputs", ref, PAIRS[target], *options)
                for d, donor in enumerate(donors):
                    if d != i:
                        distinct_lookups(task.catalog, donor, target)
                        lookups += 2 * len(GOALS)
                graph = EmptyGraph(sites(*options), old, item["goal"])
                paths.update(replay(task, graph, old, products(task, old), target))
                graph.distance.cache_clear()
                scenes += 1
    return dict(model_calls=0, heldout_scenes=scenes, projected_lookups=lookups,
                original_actions=[direct_support(pool, g) for g in groups],
                sources=[[d[k].slot for k in GOALS] for d in donors], disjoint_panel_maps=len(maps),
                unique_visible_projection_sets=1, inputs=inputs, balanced_orders=layouts(layout),
                paths=dict(paths), margins=margin_check(), synthetic=stress())


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("learning", type=Path)
    parser.add_argument("layout", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, diagnostics(args.learning, load(args.layout)))
