"""Count crossed workflow assignments. Only the observation graph is used here."""
from collections import Counter, defaultdict
from itertools import combinations, product
from math import comb

from research.build_reuse import canonical
from . import openness47_design as wide
from . import price46_design as exchange


def _links(keys):
    return sum(comb(n, 2) for n in Counter(keys).values())


def compatibility(groups):
    """Comparisons on the named streams, without reinterpreting any written workflow."""
    keys = defaultdict(list)
    for g in groups:
        solution = wide.display(wide.A, g["names"])
        other = wide.display(wide.B, g["names"])
        old = [wide.task(g, old=i) for i in range(2)]
        tariff = tuple(sorted((r["stream"], tuple(sorted(r["prices"].items())))
                              for r in old[0]["streams"]))
        keys["former_solution"].append(solution)
        keys["former_and_cheapest_after_change"].append((solution, other))
        keys["former_and_named_prices"].append((solution, tariff))
        keys["identical_training_jobs"].append(canonical(old))
    return dict(possible_pairs=comb(len(groups), 2),
                matched_pairs={name: _links(values) for name, values in keys.items()})


def _components(adjacency):
    unseen = set(adjacency)
    total = 0
    while unseen:
        total += 1
        stack = [unseen.pop()]
        while stack:
            for vertex in adjacency[stack.pop()]:
                if vertex in unseen:
                    unseen.remove(vertex)
                    stack.append(vertex)
    return total


def observation_graph(edges):
    """Vertices are author sessions and present inputs. Keep blank controls out."""
    adjacent = defaultdict(set)
    by_author = defaultdict(set)
    by_scene = {}
    past = {}
    for writer, scene, cell, source in edges:
        if scene in by_author[writer]:
            raise ValueError("Duplicate workflow exposure")
        if by_scene.setdefault(scene, cell) != cell or past.setdefault(writer, source) != source:
            raise ValueError("Unstable scene or history")
        by_author[writer].add(scene)
        adjacent["writer", writer].add(("scene", scene))
        adjacent["scene", scene].add(("writer", writer))
    rectangles = same_cell = same_source = same_both = 0
    for a, b in combinations(by_author, 2):
        shared = by_author[a] & by_author[b]
        count = comb(len(shared), 2)
        aligned = _links(by_scene[x] for x in shared)
        rectangles += count
        same_cell += aligned
        if past[a] == past[b]:
            same_source += count
            same_both += aligned
    components = _components(adjacent)
    size = sum(map(len, by_author.values()))
    return dict(writers=len(by_author), present_inputs=len(by_scene), exposures=size,
                components=components, cycle_rank=size-len(adjacent)+components,
                rectangles=rectangles, same_tariff_and_width=same_cell,
                same_training_jobs_and_solution=same_source, both_requirements=same_both)


def _design(plan, paired):
    if paired:
        exchange.allowed_slots(plan)
        pool = exchange.blocks()
    else:
        wide.allowed_slots(plan)
    edges, baselines = [], Counter()
    for g in plan["schedule"]:
        owner = g["owner"]
        sources = {}
        if paired:
            block = pool[owner-1]
            for arm in ("a", "b"):
                old = [exchange.task(block, g, writer=arm, old=i) for i in range(2)]
                sources[arm] = (exchange.prior(block, g, arm), canonical(old))
        else:
            old = [wide.task(g, old=i) for i in range(2)]
            sources["procedure"] = (wide.display(wide.A, g["names"]), canonical(old))
        for row in g["sequence"]:
            job = exchange.task(block, g, item=row) if paired else wide.task(g, item=row)
            arm = row["arm"]
            cell = row["changed"], row["width"]
            scene = canonical(job)
            if arm == ("off" if paired else "facts"):
                baselines[scene] += 1
            else:
                edges.append(((owner, arm), scene, cell, sources[arm]))
    if set(baselines) != {edge[1] for edge in edges} or set(baselines.values()) != {1}:
        raise ValueError("Baseline coverage or present-job uniqueness")
    return dict(full=observation_graph(edges), controls=len(baselines),
                changed_multi=observation_graph([e for e in edges if e[2][0] and e[2][1] > 1]))


def orientation(values):
    """A row is a writer. A column is a task. A one denotes use of the former solution."""
    if len(values) != 4 or any(type(x) is not int or x not in (0, 1) for x in values):
        raise ValueError("Four binary choices required")
    a, b, c, d = values
    if a == b and c == d and a != c:
        return "by_writer"
    if a == c and b == d and a != b:
        return "by_task"
    return "unresolved"


def counterexample():
    # A hypothetical writer-task block, separate from all real tasks and exposures.
    cases = list(product((0, 1), repeat=4))
    observed = [x for x in cases if x[0] == 1 and x[3] == 0]
    return dict(diagonal=[1, 0], completions=len(observed),
                same_diagonal=dict(Counter(map(orientation, observed))),
                complete_table=dict(Counter(map(orientation, cases))))


def design(plan46, plan47):
    return dict(v46=_design(plan46, True), v47=_design(plan47, False),
                v47_matching=compatibility(plan47["schedule"]), synthetic=counterexample())
