"""Offline input preconditions for the finite action batches in v32 and v33.

Never ask for another decision. Keep the submitted commands as an immutable
suffix. The gate diagnostic and the observed benchmark endpoint stay separate.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import compvis32_public, facts33_public
from .compvis32_design import world_of
from .receipt_conflict_control import files, physical, products, staged
from .runner import load, save
from .selective_graph import Graph, METHODS
from .split_control import edit_mask
from .split_release import PAIRS


def probe(task, graph, labels, incumbent, target, commands):
    """Test every workspace supporting the initial method, in both file orders."""
    method, *arguments = commands[0].split()
    if method not in METHODS:
        raise ValueError("Expected a first-command processing attempt")

    def run(batch):
        return physical(task, graph, batch, labels, incumbent, target)

    if run(commands) != ("absent", 0):
        raise ValueError("Expected an unexecuted first computation")
    result = dict(first_order=PAIRS.index(tuple(arguments)), batch_length=len(commands))
    if len(commands) + 2 > 16:
        return dict(result, state="budget", variants=[])
    sites = [name for name, (kind, _, _) in sorted(graph.menu.items()) if kind == method]
    if not sites:
        return dict(result, state="no_site", variants=[])
    variants = []
    for name in sites:
        price = graph.menu[name][1]
        for shard in (0, 1):
            a, b = f"read {name}/{shard}", f"read {name}/{1-shard}"
            # Controls end at the first attempt. A rejection truncates any suffix.
            for prefix in ([a], [a, a], [a, b, "reset"]):
                attempt = prefix + commands[:1]
                route, work = run(attempt)
                if (route != "absent" or work != price * (prefix.count(a) + prefix.count(b))
                        or graph.evaluate("execute", attempt)["path"][-1]["status"] != "rejected"):
                    raise ValueError("File gate failed a negative control")
            batch = [a, b] + commands
            route, work = run(batch)
            path = graph.evaluate("execute", batch)["path"]
            if path[2]["status"] != "materialized":
                raise ValueError("Both files failed to enable the requested method")
            variants.append(dict(workspace=name, first_shard=shard, route=route, work=work))
    outcomes = {(v["route"], v["work"]) for v in variants}
    if len(outcomes) > 1:
        return dict(result, state="ambiguous", variants=variants)
    route, work = outcomes.pop()
    return dict(result, state="fixed", variants=variants, route=route, work=work)


def cases(plan, rows, items, root):
    owners = {p["name"]: p["owner"] for p in plan["schedule"]}
    cache = {}
    for r, item in zip(rows, items, strict=True):
        world = world_of(owners[r["group"]], r)
        if r["slot"] != item["slot"] or item["delivered"] != (item["route"] == "target"):
            raise ValueError("Unaligned records")
        result = dict(slot=r["slot"], scene=r["scene"], side=r["side"], arm=r["arm"],
                      display=item["display"], writer=r["writer"], observed=item["route"],
                      incumbent=r["incumbent"], target=r["target"], width=r["width"])
        commands = r["commands"]
        if not commands or commands[0].split()[0] not in METHODS:
            yield result
            continue
        if (item["route"] != "absent" or item["work"] or item["executed"] != 1
                or not item["rejected"]):
            raise ValueError("Wrong precondition for the first operation")
        key = r["scene"], r["side"]
        if key not in cache:
            base, layout = files(root/str(key), world, r["heldout"], r["menu_seed"])
            cache[key] = base, layout, products(base, world.target)
        base, layout, labels = cache[key]
        incumbent = r["incumbent"]
        old = PAIRS[incumbent]
        graph = Graph(layout, old, edit_mask(old, PAIRS[world.target]))
        task = staged(base, world, incumbent)
        result["probe"] = probe(task, graph, labels, incumbent, world.target, commands)
        graph.distance.cache_clear()
        yield result


def label(case):
    """Leave all other batches unchanged. Unresolved batches get no imputation."""
    if "probe" not in case:
        return case["observed"]
    check = case["probe"]
    return check["route"] if check["state"] == "fixed" else check["state"]


def partition(rows, displays):
    """Keep the same enrolled pairs even if an insertion cannot be evaluated."""
    cells, blocks = defaultdict(Counter), defaultdict(dict)
    for case in rows:
        display, arm = case["display"], case["arm"]
        key = arm, case["scene"], case["side"], case["target"], case["incumbent"], case["writer"]
        block = blocks[key]
        if display in block:
            raise ValueError("Repeated display")
        block[display] = case
        count = cells[arm+"_"+display]
        count["n"] += 1
        count["observed_"+case["observed"]] += 1
        count["diagnostic_"+label(case)] += 1
        if "probe" in case:
            check = case["probe"]
            count["first_rejected"] += 1
            count["inserted_"+label(case)] += 1
            count["variants"] += len(check["variants"])
            count["first_order_today"] += int(check["first_order"] == case["target"])
            if check["state"] == "fixed":
                count["inserted_work"] += check["work"]
    pairs = defaultdict(Counter)
    for (arm, *_), block in blocks.items():
        if set(block) != set(displays):
            raise ValueError("Unmatched pair")
        before, after = (block[k] for k in displays)
        count = pairs[arm]
        count["n"] += 1
        for prefix, left, right in (("observed", before["observed"], after["observed"]),
                                    ("diagnostic", label(before), label(after))):
            count[f"{prefix}_{left}_to_{right}"] += 1
        for direction, hit, miss in (("loss", before, after), ("gain", after, before)):
            if hit["observed"] == "target" and miss["observed"] != "target":
                explanation = ("missing_input_then_"+label(miss) if "probe" in miss
                               else "unchanged_"+miss["observed"])
                count[direction+"_"+explanation] += 1
    return dict(cells=cells, pairs=pairs)


def analyze(source, library, displays):
    plan, public, ledger = (load(source/p) for p in ("plan.json", "actions.json", "model-decisions.json"))
    rows = library.restore(plan, public, ledger)[0]
    details = library.details(plan, rows, ledger, public["pipe_required"])
    with TemporaryDirectory() as tmp:
        cases_all = list(cases(plan, rows, details, Path(tmp)))
    return dict(**partition(cases_all, displays), displays=displays, cases=cases_all)


def derive(previous, current, output):
    save(output, dict(model_calls=0, post_hoc=True, edits="two_reads_before_first_processing_only",
                      v32=analyze(previous, compvis32_public, ("withheld", "shown")),
                      v33=analyze(current, facts33_public, ("facts", "plus"))))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("previous", "current", "output"):
        parser.add_argument(name, type=Path)
    derive(**vars(parser.parse_args()))
