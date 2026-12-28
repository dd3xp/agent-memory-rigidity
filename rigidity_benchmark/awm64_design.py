"""Replay the registered v47 jobs with fresh writers, plus a detached service experiment."""

from hashlib import sha256
import json
from pathlib import Path
from random import Random

from research.build_reuse import canonical
from . import openness47_design as h
from . import reversal63_design as services
from .practice_fees import Tariff
from .schedule_offers import require

STUDY = "release-v64-awm-main"
SOURCE = Path(__file__).resolve().parents[1] / "research/benchmark-results/release-v47-openness/plan.json"
PIN = "7af9a20fb0ac8d61235134b46f8fac9be1450908e160a3c56addbb95d523a5ba"
MODELS = {"main31": "gemini-3.1-flash-lite", "main35": h.SOURCE, "fee": h.SOURCE}
LIMITS = {"main31": 1280, "main35": 1280, "fee": 216}
ARMS = ("facts", "procedure", "awm_lm", "awm_rule")
MENUS = {"low0": (2, 0), "low1": (3, 1), "low2": (4, 2), "high0": (6, 0), "high2": (8, 2)}


def replica():
    raw = SOURCE.read_bytes()
    require(sha256(raw).hexdigest() == PIN)
    data = json.loads(raw)
    require(canonical(h.build(data["draw"])) == canonical(data))
    return data


def _main(original, rng, slot):
    groups = []
    for sheet in original["schedule"]:
        group = {k: v for k, v in sheet.items() if k not in ("acquisition", "sequence")}
        practice = [slot() for _ in range(2)]
        writing = {m: slot() for m in rng.sample(["procedure", "awm_lm"], 2)}
        sequence = []
        for x in sheet["sequence"][::2]:
            for arm in rng.sample(ARMS, 4):
                sequence.append(dict(slot=slot(), arm=arm, width=x["width"], changed=x["changed"]))
        groups.append(dict(**group, practice=practice, writing=writing,
                           pick=rng.randrange(2), sequence=sequence))
    return groups


def _fees(seed, rng, slot):
    def pair(rate, fees, **data):
        return dict(visits=[slot(), slot()], rate=rate, fees=list(fees), **data)

    groups = []
    for i, base in enumerate(services.build(seed)["schedule"][::2], 1):
        practice = [pair(rate, (7, 3)) for rate in (46, 42)]
        write = slot()
        sequence = [pair(22, MENUS[m], menu=m, arm=arm) for m in rng.sample(list(MENUS), 5)
                    for arm in rng.sample(ARMS[:2], 2)]
        groups.append(dict(owner=i, names=base["names"], reverse=base["reverse"], flip=base["flip"],
                           label="bundle", practice=practice, write=write, sequence=sequence))
    require(len(groups) == 8)
    return groups


def build(seed):
    require(len(seed) == 64 and set(seed) <= set("0123456789abcdef"))
    original = replica()
    slots = iter(f"formal-{i:04}" for i in range(1, 2505))
    plan = {}
    for lane in MODELS:
        rng = Random(f"{STUDY}/{lane}/{seed}")
        plan[lane] = (_fees(seed, rng, slots.__next__) if lane == "fee" else
                      _main(original, rng, slots.__next__))
    require(next(slots, None) is None)
    return plan


def allowed_slots(plan):
    result = {}
    for lane, groups in plan.items():
        for g in groups:
            if lane == "fee":
                learn = [s for job in g["practice"] for s in job["visits"]] + [g["write"]]
                test = [s for job in g["sequence"] for s in job["visits"]]
            else:
                learn = g["practice"] + sorted(g["writing"].values())
                test = [job["slot"] for job in g["sequence"]]
            for phase, pool in (("acquisition", learn), ("evaluation", test)):
                for slot in pool:
                    require(slot not in result)
                    result[slot] = dict(phase=phase, lane=lane, model=MODELS[lane], block=g["owner"])
    require(sorted(result) == [f"formal-{i:04}" for i in range(1, 2505)])
    return result


def qualification():
    summary = h.qualification(replica())
    base = {}
    for key, fees in MENUS.items():
        tariff = Tariff(22, *fees)
        bills = {(s, i, j): tariff.invoice(s, [i, j]) for s in ("review", "bundle")
                 for i in range(8) for j in range(8) if i == j or s == "review"}
        shifted = {path: value - 2 * int(key[-1]) for path, value in bills.items()}
        require(len(bills) == 72 and base.setdefault(key[:-1], shifted) == shifted)
        require(min(bills, key=bills.get)[0] == ("review" if key.startswith("low") else "bundle"))
    return dict(jobs=summary["jobs"], fee_paths=72 * len(MENUS), procs=summary["enumerated"])
