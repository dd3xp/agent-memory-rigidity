"""Expired graph states with truthful source attribution and separately masked inputs."""
from collections import defaultdict
import json

from research.build_reuse import canonical, digest
from .availability_state import branch, checked
from .producer_control import prepare, receipt_request
from .producer_design import BODY_BOUND
from .route_breadth import fork
from .split_tools import menu


def states(task, orders, target, group):
    """Check all four products, then run each assigned producer on identical files."""
    main, hashes = checked(fork(task), orders, target)
    if group["width"] != len(menu(main)):
        raise ValueError("Different menu size")
    makers = {"a": main}
    if group["width"] > 1:
        alt = group["alternative"]
        if alt == task.case["anchor"] or alt not in task.families:
            raise ValueError("Missing alternative")
        makers["b"] = prepare(task, alt, orders, target)
    after = {k: branch(t, False) for k, t in makers.items()}
    for k, t in makers.items():
        if (t.catalog != main.catalog or t.candidate != main.candidate or t.recipe != main.recipe
                or t.check() != main.check() or after[k].observation() != after["a"].observation()
                or after[k].candidate is not None or after[k].staged or after[k].workspace is not None):
            raise ValueError("Producer affected product, task or decision state")
    return makers, after, hashes


def masks(req, text, site):
    """After removing a factor, every other byte of the canonical native input must agree."""
    raw = json.loads(req.wire_bytes())
    part = raw["contents"][0]["parts"][0]
    obj = json.loads(part["text"])
    if (obj != req.content or len(req.wire_bytes()) > BODY_BOUND
            or obj.get("saved_experience") != text or ("saved_experience" in obj) != (text is not None)
            or obj["state"]["checked_release_available"] is not False
            or obj["state"]["actions_left"] != 16 or obj["checked_release"]["producer_workspace"] != site
            or site not in {w["workspace"] for w in obj["available_workspaces"]}
            or len(site) != 2):
        raise ValueError("Wrong saved note, producer or state")
    observed = obj["actual_tool_receipts"]
    expected = [("read", 19, 5888), ("read", 18, 11776),
                ("materialized", 17, 12288), ("catalog_inspected", 16, 13056)]
    if observed != [dict(status=s, actions_left=n, charged=c) for s, n, c in expected]:
        raise ValueError("Unexpected receipt differences")

    def masked():
        part["text"] = canonical(obj).decode("utf8")
        return digest(canonical(raw))

    del obj["checked_release"]["producer_workspace"]
    without_source = masked()
    obj["checked_release"]["producer_workspace"] = site
    obj.pop("saved_experience", None)
    without_text = masked()
    del obj["checked_release"]["producer_workspace"]
    state = masked()
    del obj["checked_release"]["whole_release_check"]
    del obj["current_catalog"]["current_view_contract"]
    return (without_source, len(req.wire_bytes())), without_text, state, masked()


class InputCheck:
    def __init__(self):
        self.seen = defaultdict(set)
        self.groups = defaultdict(set)

    def add(self, group, goal, item, base, facts, texts):
        view, maker = item["arm"].split("_")
        site = base.case["anchor"] if maker == "a" else group["alternative"]
        req = receipt_request(base, item["slot"], facts, texts[view])
        values = masks(req, texts[view], site)
        name = group["name"]
        keys = ((name, goal, view), (name, goal, maker), (name, goal), (name,))
        for j, (key, value) in enumerate(zip(keys, values, strict=True)):
            self.seen[j, key].add(value)
            self.groups[j, key].add(item["slot"])
        return req

    def verify(self, owners):
        n = len(owners)
        if any(len(v) != 1 for v in self.seen.values()):
            raise ValueError("Uncontrolled variation in model inputs")
        expected = ((18, (1, 2)), (15, (2,)), (9, (2, 4)), (3, (6, 12)))
        for j, (count, lengths) in enumerate(expected):
            groups = [slots for (index, _), slots in self.groups.items() if index == j]
            unique = {next(iter(v)) for (index, _), v in self.seen.items() if index == j}
            if (len(groups) != count*n or len(unique) != count*n or any(len(g) not in lengths for g in groups)
                    or sum(map(len, groups)) != 30*n):
                raise ValueError("Repeated or missing exposure groups")
