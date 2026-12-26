"""Inventory the released folders. First-parent file order is not registration time."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from .acquisition_roles import FOLLOWUP, ROOT, encode, read, require, rows
from .opposed_sources import DATA, registration

REPO = ROOT.parents[1]
PROTOCOLS = ROOT.parent / "protocols"
OUT = DATA.parent / "release-scope"
ENDPOINTS = DATA / "endpoints.csv"
AMENDMENT = PROTOCOLS / "cross-model-memory-transport-amendment-20261214.json"
EARLY = {3: "opportunity-factorial-20261212.json", 4: "semantic-applicability-20261213.json",
         5: "cross-model-memory-20261214.json"}
LATE = {43: "analysis/summary.json", 44: "outcomes.csv", 45: "stopped-groups.json",
        46: "counts.json"}


def version(folder):
    return int(folder.name.split("-")[1][1:])


def releases():
    # Scope is frozen at v46. Six distinct public directories carry version 2.
    folders = [d for d in ROOT.glob("release-v*-*") if d.is_dir() and version(d) <= 46]
    require(Counter(map(version, folders)) == Counter([*range(1, 47), *[2]*5]), "Inventory changed")
    return sorted(folders, key=lambda d: (version(d), d.name))


def select_controls(folder):
    """One publication marker per release. No assumptions about earlier private runs."""
    v = version(folder)
    marker = "result.json" if v <= 16 else "analysis/scores.json" if v <= 42 else LATE[v]
    result = folder / marker
    require(result.is_file(), "Missing result marker")
    if v == 1 or folder.name == "release-v2-optional-catalog-20261209":
        return None, None, result, "no_separate_plan"
    plan, = folder.glob("*plan.json")
    if v == 2:
        protocol = plan
    else:
        protocol = PROTOCOLS / EARLY[v] if v in EARLY else registration(v)
        require(read(plan)["study"] == read(protocol)["study"], "Wrong schedule")
        if v >= 6:
            require(read(protocol)["study"] == folder.name, "Wrong study")
    if v <= 14:
        key = plan.stem.replace("-", "_") + "_sha256" if v <= 3 else "plan_sha256"
        holder, link = result, "result_bytes"
    else:
        holder, key, link = protocol, "plan_sha256", "protocol_bytes"
    raw = plan.read_bytes()
    if v == 20:
        raw = json.dumps(read(plan), sort_keys=True, separators=(",", ":")).encode("utf8")
        link = "protocol_canonical"
    require(sha256(raw).hexdigest() == read(holder)[key], "Plan hash mismatch")
    return protocol, plan, result, link


def chronology():
    """Read the Git graph, not local mtimes. Only store path order, never commit identities."""
    log = subprocess.check_output(
        ["git", "log", "--first-parent", "--reverse", "--no-renames", "--name-only",
         "--format=@@%H", "HEAD", "--", "research/protocols", "research/benchmark-results"],
        cwd=REPO, encoding="utf8")
    order = defaultdict(list)
    n = 0
    for line in log.splitlines():
        if line.startswith("@@"):
            n += 1
        elif line.strip():
            order[REPO / line].append(n)
    return order


def phase(order, protocol, plan, marker):
    """Require a single introduction of each marker. Flag changes for manual examination."""
    def once(path):
        events = order.get(path, ())
        require(len(events) == 1, "Check absent or revised evidence")
        return events[0]

    published = once(marker)
    require(published < once(ENDPOINTS), "Index was not subsequent")
    if plan is None:
        return "no_separate_plan"
    ready = max(once(protocol), once(plan))
    if protocol == PROTOCOLS / EARLY[5]:
        amendment = once(AMENDMENT)
        require(ready < amendment < published, "Review transport amendment")
        ready = amendment
    require(ready <= published, "Check late planning")
    return "earlier" if ready < published else "same_commit"


def inventory(order=None):
    panel = rows(ENDPOINTS)
    by_release = Counter(int(r["version"]) for r in panel)
    tests = Counter(int(r["version"]) for r in panel if r["two_sided"])
    for folder in releases():
        v = version(folder)
        protocol, plan, marker, link = select_controls(folder)
        selected = v in by_release and (v != 2 or folder == FOLLOWUP)
        if selected:
            expected = {(r["protocol"], r["protocol_sha256"]) for r in panel if int(r["version"]) == v}
            require(expected == {(protocol.name, sha256(protocol.read_bytes()).hexdigest())},
                    "Wrong index reference")
        row = dict(version=v, release=folder.name, indexed_rows=by_release[v] if selected else 0,
                   indexed_tests=tests[v] if selected else 0, protocol=protocol.name if protocol else "",
                   amendment=AMENDMENT.name if v == 5 else "", plan=plan.name if plan else "",
                   marker=marker.relative_to(folder).as_posix(), schedule_link=link)
        if order is not None:
            row["public_order"] = phase(order, protocol, plan, marker)
        yield row


def check(*, git_history=False):
    actual = list(inventory(chronology() if git_history else None))
    target = OUT / "inventory.csv"
    if not git_history:
        # This snapshot lets a public export check membership, not simulate Git history.
        archived = rows(target)
        require(len(archived) == len(actual), "Incomplete census")
        for row, record in zip(actual, archived):
            row["public_order"] = record["public_order"]
    require(Counter(r["public_order"] for r in actual) ==
            {"earlier": 47, "same_commit": 2, "no_separate_plan": 2}, "Publication counts")
    require(encode(actual) == target.read_bytes(), "Inventory mismatch")
    return len(actual)


if __name__ == "__main__":
    print(check(git_history=True), "release folders checked against Git publication order")
