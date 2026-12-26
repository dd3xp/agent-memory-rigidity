"""Recover finite visible examples and observed actions from v34 to v36."""

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from zipfile import ZipFile

from rigidity_benchmark.bank_exposure import expose, HIDDEN
from rigidity_benchmark.pair36_trial import display, examples
from rigidity_benchmark.split_release import CONTRACTS, PAIRS, STREAMS
from .acquisition_roles import ROOT, read, require
from .cue_paths import certify, Certificate
from .cue_policies import Example, Pair, Screen
from .opposed_sources import catalog, panels, registration, release
from .record_routes import trace, Trace

DATA = ROOT / "identification-controls" / "visible-cues"
STUDIES = (34, 35, 36)


def verify_inputs(version):
    """Pin the original archive and all entries without loading code from an archive."""
    root = release(version)
    manifest, verified = (read(root / n) for n in ("source-manifest.json", "verification.json"))
    source = root / "executor-source.zip"
    pins = manifest["source_pins"]
    require(manifest["study"] == verified["study"] == root.name and
            manifest["source_sha256"] == verified["source_sha256"] == sha256(source.read_bytes()).hexdigest()
            and len(pins) == verified["source_pins"], "Frozen source not identified")
    require(sha256(registration(version).read_bytes()).hexdigest() == manifest["protocol_sha256"]
            and sha256((root / "plan.json").read_bytes()).hexdigest() == manifest["plan_sha256"],
            "Wrong scheduled study")
    with ZipFile(source) as bundle:
        require(len(set(bundle.namelist())) == len(bundle.namelist()), "Duplicate archive entries")
        for name, digest in pins.items():
            payload = bundle.read(name)
            require(sha256(payload).hexdigest() == digest, "Original module mismatch")
            if name.startswith("rigidity_benchmark/") and name.endswith(".py"):
                path = ROOT.parents[1] / name
                require(path.resolve().is_relative_to((ROOT.parents[1] / "rigidity_benchmark").resolve()),
                        "Unexpected source path")
                # Git may check Python out with platform newlines. Archive hashes above are exact.
                require(path.read_text(encoding="utf-8") == payload.decode().replace("\r\n", "\n"),
                        "Checked-out executor differs from study source")
    receipt = read(root / "reproduction.json")
    names = ["actions.json", "analysis/paths.json"]
    if version == 34:
        names.append("analysis/learning.json")
    for name in names:
        require(sha256((root / name).read_bytes()).hexdigest() ==
                (receipt["inputs"] | receipt["outputs"])[name], "Unverified finite projection")


def learning():
    """Rebuild just rule labels and executed operands, including overwritten actions."""
    source = release(34)
    plan = read(source / "plan.json")
    lessons = read(source / "actions.json")["lessons"]
    outcomes = read(source / "analysis/learning.json")
    records = {}
    for row, action in zip(outcomes, lessons, strict=True):
        owner, episode = row["owner"], row["episode"]
        unit = plan["acquisition"][owner - 1]
        require(row["slot"] == action["slot"] == unit["slots"][f"old-{owner}-{episode-1}-finish_split_release"]
                and (owner, episode) not in records, "Learning slot changed")
        require(row["path"][0]["status"] == "catalog_inspected", "Unobserved historical view")
        views = {s: CONTRACTS[key] for s, key in zip(STREAMS, unit["lesson"]["orders"], strict=True)}
        events = [dict(action=cmd.split(), status=p["status"])
                  for cmd, p in zip(action["executed"], row["path"][1:], strict=True)]
        require((row["outcome"] == "delivered") == bool(events and events[-1]["status"] == "published"),
                "Mismatched publication")
        records[owner, episode] = dict(observed_catalog=dict(current_view_contract=views),
                                       events=events, outcome=row["outcome"])
    require(len(records) == 32 and sum(x["outcome"] == "delivered" for x in records.values()) == 29,
            "Different historical panel")
    return records


def pair(views, cmd):
    require(len(cmd) == 3 and tuple(cmd[1:]) in PAIRS, "Missing historical operands")
    keys = tuple(views[s] for s in STREAMS)
    require(keys == tuple(CONTRACTS[o] for o in cmd[1:]), "Successful example incompatible with label")
    return Example(keys, tuple(cmd[1:]))


def shown(version, schedule, group, item, banks):
    if version == 36:
        selection = display(item, examples(group, schedule, banks))
        return tuple(pair(r["current_view_contract"], r["final_action"]) for r in selection)
    mode = item.get("mode", "full")
    records = expose(banks[group["owner"]], mode)
    seen = []
    for record in records:
        if record["outcome"] != "delivered":
            continue
        step, end = record["events"][-2:]
        require(step["status"] == "materialized" and end["action"] == ["publish"]
                and end["status"] == "published", "Earlier or unfinished product")
        if mode == "masked":
            require(step["action"][1:] == [HIDDEN, HIDDEN], "Mask did not hide both arguments")
            continue
        seen.append(pair(record["observed_catalog"]["current_view_contract"], step["action"]))
    return tuple(seen)


@dataclass(frozen=True)
class Actual:
    commands: tuple[str, ...]
    costs: tuple[int, ...]
    catalog: int
    published: Pair | None
    checked: Trace


def executed(row, raw, path):
    verified = trace(row, raw, path)
    steps = path["path"]
    commands = tuple((raw["commands"] or [])[:len(steps)])
    submitted = tuple(commands[-2].split()[1:]) if verified.outcome is not None else None
    return Actual(commands, tuple(p["cost"] for p in steps), int(row["catalog"]), submitted, verified)


@dataclass(frozen=True)
class Panel:
    version: int
    mode: str
    scene: tuple
    screen: Screen
    certificate: Certificate
    actual: dict[str, Actual]


def load_panels(version, history):
    root = release(version)
    _, slots, rows = catalog(version)
    panels(version, slots, rows)
    schedule = read(root / "plan.json")["schedule"]
    banks = {g["owner"]: [history[h, k] for h in g["sources"] for k in (1, 2)] for g in schedule}
    paths = read(root / "analysis/paths.json")
    raw = read(root / "actions.json")["decisions"]
    commands = {x["slot"]: x for x in raw}
    require(len(raw) == len(commands) and rows.keys() == paths.keys() == commands.keys(), "Slot join")
    certificates, cues = {}, {}
    observed = defaultdict(dict)
    exposures = {34: "full", 36: "paired"}
    for slot, (owner, item) in slots.items():
        group = schedule[owner - 1]
        scene = owner, item["scene"], item["width"]
        mode = item["mode"] if version == 35 else exposures[version]
        key = scene, mode
        spec = tuple(item[k] for k in ("reference", "target", "rotation", "goal"))
        if scene not in certificates:
            certificates[scene] = spec, certify(group, item)
        old_spec, cert = certificates[scene]
        require(spec == old_spec and group["owner"] == owner, "Within-scene alignment")
        screen = cert.screen(shown(version, schedule, group, item, banks))
        require(cues.setdefault(key, screen) == screen, "Different demonstrations in one comparison")
        require(item["arm"] not in observed[key], "Repeated decision")
        observed[key][item["arm"]] = executed(rows[slot], commands[slot], paths[slot])
    require(len(certificates) == (16 if version == 35 else 32), "Scene count")
    for key, actual in observed.items():
        scene, mode = key
        require(actual.keys() == {"fixed_history", "matched", "east", "west"}, "Incomplete scene")
        yield Panel(version, mode, scene, cues[key], certificates[scene][1], actual)


def all_panels():
    for version in STUDIES:
        verify_inputs(version)
    history = learning()
    return [panel for version in STUDIES for panel in load_panels(version, history)]
