"""Keep the observed action path and change only the last processing arguments."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from .mirror39_design import world_of
from .receipt_conflict_control import files, physical, products
from .mirror_correction import ARMS, stage
from .selective_graph import Graph
from .split_control import edit_mask
from .split_release import PAIRS


def verify(plan, rows, items):
    """File-backed witness for the cost of each submitted order, without new decisions."""
    summary, witnesses = {a: Counter() for a in ARMS}, []
    with TemporaryDirectory() as temp:
        cache = {}
        for record, row in zip(rows, items, strict=True):
            if record["slot"] != row["slot"]:
                raise ValueError("Changed command order")
            scene = world_of(row["panel"], record)
            key = record["scene"]
            if key not in cache:
                base, layout = files(Path(temp)/str(key), scene, record["heldout"], record["menu_seed"])
                cache[key] = base, layout, products(base, scene.target)
            base, layout, labels = cache[key]
            incumbent = record["incumbent"]
            task = stage(base, scene)
            old = PAIRS[incumbent]
            g = Graph(layout, old, edit_mask(old, PAIRS[scene.target]))
            commands = record["commands"]
            info = summary[row["arm"]]
            info["n"] += 1
            if commands is None:
                if row["route"] != "absent" or row["work"] != 0:
                    raise ValueError("Non-executed decision received credit")
                info["absent"] += 1
                continue

            def confirm(batch):
                return physical(task, g, batch, labels, incumbent, scene.target)

            route, work = confirm(commands)
            if (route, work) != (row["route"], row["work"]):
                raise ValueError("Reconstructed product or charge mismatch")
            if route in ("absent", "direct", "target"):
                info[route] += 1
                g.distance.cache_clear()
                continue
            method, *args = commands[-2].split()
            if commands[-1] != "publish" or method != row["last_method"]:
                raise ValueError("No final computation to hold fixed")
            variants = []
            for n, orders in enumerate(PAIRS):
                batch = commands[:-2] + [" ".join((method, *orders)), "publish"]
                outcome, cost = confirm(batch)
                if cost != work or (outcome == "target") != (n == scene.target):
                    raise ValueError("Incorrect single-solution support")
                variants.append(outcome)
            changes = sum(x != y for x, y in zip(args, PAIRS[scene.target], strict=True))
            if changes != (2 if route == "both_wrong" else 1) or len(set(variants)) != 4:
                raise ValueError("Misidentified repair")
            info["repairable"] += 1
            info["one_argument" if changes == 1 else "two_arguments"] += 1
            info["repairable_work"] += work
            witnesses.append(dict(slot=row["slot"], arm=row["arm"], work=work, route=route,
                                  method=method, arguments_changed=changes, order_variants=variants))
            g.distance.cache_clear()
    return dict(model_calls=0, interventions="last_argument_pair_only", summary=summary,
                witnesses=witnesses)
