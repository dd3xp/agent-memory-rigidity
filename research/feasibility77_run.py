"""Fixed v77 calibration. Freeze both test panels before issuing either one."""
import json

from research.build_reuse import canonical, digest
from research.check_feasibility77 import audit, check
from research.feasibility77_recovery import (
    Boundary, LOGICAL, RECOVERABLE, RETRIES, count_environment, inspect_slot,
)
from research.feasibility77_replay import reconstruct
from rigidity_benchmark import feasibility77_pairs as pairs
from rigidity_benchmark import feasibility77_request as task
from rigidity_benchmark.cross_model import invoke, save_same
from rigidity_benchmark.durable_native import DurableNative, InfrastructurePause, NativeArchive
from rigidity_benchmark.prepared_https import PrepareBeforeIntent
from rigidity_benchmark.structure72_request import Request
from rigidity_benchmark.structure72_split import census, get

DOMAINS = ("route", "schedule")


def slot(i):
    check(1 <= i <= LOGICAL, "assignment index")
    return f"formal-{i:04}"


def layout(allocation):
    domain = allocation["domain"]
    check(domain in DOMAINS and len(allocation["sample"]) == 64, "domain or size")
    roster = {}
    for i, h in enumerate(allocation["sample"]):
        check(h["owner"] == i + 1, "owner")
        shared = dict(owner=i+1, domain=domain, model=pairs.MODEL)
        for n, phase in enumerate(("practice", "practice", "write")):
            roster[slot(3*i+n+1)] = dict(**shared, phase=phase)
        for j, (clock, price, arm) in enumerate(h["sequence"]):
            roster[slot(193+8*i+j)] = dict(**shared, phase="test", clock=clock, price=price, arm=arm)
    check(len(roster) == LOGICAL, "incomplete allocation")
    return roster


class Transport(PrepareBeforeIntent, DurableNative):
    """A fresh ledger in each domain. Never infer an attempt budget from a result count."""

    def __init__(self, root, allocation, routes, keys, **options):
        check(not root.exists(), "live root exists")
        super().__init__(root, layout(allocation), routes, keys, **options)
        self.started = 0
        self.extra = 0
        self.in_call = False

    def retry_after(self, provider, headers, ordinal):
        if provider.get("error") == "http" and provider.get("status") in RECOVERABLE:
            return super().retry_after(provider, headers, ordinal)
        return None

    def __call__(self, request):
        self.in_call = False
        return super().__call__(request)

    def _wait(self, kind, earliest, first):
        if self.started >= LOGICAL+RETRIES or (self.in_call and self.extra >= RETRIES):
            raise InfrastructurePause("No remaining attempts for this domain")
        super()._wait(kind, earliest, first)
        self.started += 1
        self.extra += int(self.in_call)
        self.in_call = True


def validate(allocation, proof):
    """Use the sealed price index, never the answers, to validate each episode."""
    from research.feasibility77_holdout import signatures
    from research.feasibility77_order import verify
    from research.feasibility77_replay import feasible
    domain = allocation["domain"]
    check(allocation["prior_sha256"] == proof["prior_sha256"], "exclusion mismatch")
    schedules, reserved = [], set()
    for h in allocation["sample"]:
        family = h["family"]
        audit(domain, family)
        reserved.update(signatures(domain, family))
        order = []
        for t, p, arm in h["sequence"]:
            best = min(feasible(domain, family["tests"][t][p]).values())
            order.append((t, "switch" if best == 88 else "keep", arm))
        schedules.append(tuple(order))
    verify(tuple(schedules))
    check(len(reserved) == 256 and sorted(reserved) == allocation["new_signatures"], "overlap")
    body = "".join(k+"\n" for k in sorted(reserved)).encode()
    check(digest(body) == proof["signatures_sha256"], "calibration signatures")
    layout(allocation)


class Panel:
    def __init__(self, root, allocation, adapter):
        self.root, self.allocation, self.client = root, allocation, adapter
        self.domain = allocation["domain"]
        self.histories, self.jobs, self.log = [], [], []
        self.slots, self.rows = layout(allocation), {}
        self.replay = type(adapter) is NativeArchive
        self.ids = set()
        self.unknown = {}
        check(adapter.root == root/"rpc", "wrong store")
        check(self.replay or type(adapter) is Transport, "wrong adapter")
        if not self.replay:
            check(not (root/"suite").exists() and adapter.allowed == self.slots, "not fresh")

    def record(self, name, data):
        path = self.root/"suite"/(name+".json")
        if self.replay:
            check(path.read_bytes() == canonical(data) + b"\n", "changed checkpoint")
        else:
            check(not path.exists(), "duplicate checkpoint")
            save_same(path, data)

    def issue(self, request):
        key = request.slot
        check(type(request) is Request and request.kind == "google" and request.model == pairs.MODEL,
              "native request")
        check(key in self.slots and key not in self.rows, "slot reused")
        wire = request.wire_bytes()
        config = json.loads(wire)["generationConfig"]
        check(len(wire) <= 32768 and config["thinkingConfig"]["thinkingLevel"] == "HIGH"
              and config["maxOutputTokens"] == 8192, "request limits")
        self.rows[key] = request
        # An unanswered transport attempt can never become a known model action.
        if self.replay and not (self.client.root/"results"/(key+".json")).exists():
            edge = inspect_slot(self.client.root, request)
            check(edge.state == "unknown", "missing paid result")
            self.unknown[key] = edge.attempts
            return None
        try:
            _, reply, args = invoke(self.client, request, self.log)
        except InfrastructurePause:
            edge = inspect_slot(self.client.root, request)
            if self.replay or edge.state != "unknown":
                raise
            record = self.client.root/"attempts"/f"{key}.attempt-{edge.attempts}.json"
            if not record.is_file() or get(record)["network_error"] not in (
                    "TimeoutError", "RemoteDisconnected", "ConnectionResetError", "IncompleteRead"):
                raise
            self.unknown[key] = edge.attempts
            # Isolate one known transport loss. Stop a recurring outage for diagnosis.
            if len(self.unknown) > 1:
                raise
            return None
        check(reply.response_id and reply.response_id not in self.ids, "response reused")
        self.ids.add(reply.response_id)
        if request.content["operation"] == "save_workflow_memory":
            if reply.status == "completed" and pairs.valid_note(args):
                return args["workflow"]
            return None
        receipt = task.execute(self.domain, request.content["job"], args, reply.status)
        return dict(args=args if receipt["plan"] is not None else None, receipt=receipt)

    def acquire(self):
        for i, h in enumerate(self.allocation["sample"]):
            family = h["family"]
            episodes, practice, note = [], [], None
            for j, job in enumerate(family["practice"]):
                if len(episodes) != j:
                    practice.append(None)
                    continue
                content = task.request_content(self.domain, job, episodes[-1] if episodes else None)
                entry = self.issue(Request(slot(3*i+j+1), pairs.MODEL, content))
                practice.append(entry)
                if entry is not None:
                    episodes.append(pairs.episode(job, entry["receipt"]))
            if len(episodes) == 2:
                note = self.issue(pairs.writing(self.domain, slot(3*i+3), episodes))
            result = dict(family=digest(canonical(family)), practice=practice, workflow=note is not None, tests=[])
            self.record(f"history-{i+1:03}", dict(result=result, note=note))
            self.histories.append(result)
            positions = {tuple(key): slot(193+8*i+j) for j, key in enumerate(h["sequence"])}
            check(len(positions) == 8, "two independent arms per job")
            requests = {}
            if len(episodes) == 2:
                for t, line in enumerate(family["tests"]):
                    for p, job in enumerate(line):
                        names = {k: positions[t, p, k] for k in ("facts", "self")}
                        group = pairs.paired(self.domain, job, episodes, note, names)
                        requests.update({req.slot: req for req in group.values()})
            for (t, p, arm), key in positions.items():
                mark = digest(canonical(family["tests"][t][p]))
                self.jobs.append((i, key, dict(clock=t, price=p, arm=arm, job=mark), requests.get(key)))
        check(len(self.jobs) == 512, "unfrozen tests")
        frozen = {key: req.sha256 if req else None for _, key, _, req in self.jobs}
        self.record("freeze", frozen)
        return frozen

    def tests(self, frozen):
        for i, key, item, req in self.jobs:
            check((req.sha256 if req else None) == frozen[key], "changed test")
            entry = self.issue(req) if req else None
            row = dict(item, entry=entry)
            self.record(key, row)
            self.histories[i]["tests"].append(row)
        complete = dict(histories=self.histories, audit=self.log, unknown=self.unknown)
        self.record("complete", complete)
        return complete

    def verify(self):
        root = self.client.root
        edges = {key: inspect_slot(root, self.rows[key]) if key in self.rows else Boundary("unsent", 0)
                 for key in self.slots}
        counts = count_environment(edges)
        check(counts.get("terminal", 0) == len(self.log) and counts.get("unknown", 0) == len(self.unknown),
              "ledger census")
        attempts = {f"{k}.attempt-{i+1}.json" for k, edge in edges.items() for i in range(edge.attempts)}
        census(root, set(self.rows), attempts)
        results = {k+".json" for k in self.rows.keys()-self.unknown.keys()}
        check({p.name for p in (root/"results").iterdir()} == results, "extra results")
        for key, req in self.rows.items():
            meta = get(root/"requests"/(key+".json"))
            check(all(meta[k] == v for k, v in self.slots[key].items()), "cross-assignment")
        for h, record in zip(self.allocation["sample"], self.histories, strict=True):
            reconstruct(self.domain, h["family"], record)
        return counts


def execute(root, allocations, clients, *, replay):
    """One sequential route. The joint freeze must exist before either domain starts tests."""
    panels = [Panel(root/d, allocations[d], clients[d]) for d in DOMAINS]
    check(all(p.replay is replay for p in panels), "mixed live and replay")
    frozen = {p.domain: p.acquire() for p in panels}
    joint = digest(canonical(frozen))
    panels[0].record("both-frozen", dict(sha256=joint))
    for p in panels:
        p.tests(frozen[p.domain])
    check(panels[0].ids.isdisjoint(panels[1].ids), "response identity across domains")
    if replay:
        return {p.domain: p.verify() for p in panels}
    return {p.domain: dict(physical=p.client.started, retries=p.client.extra) for p in panels}
