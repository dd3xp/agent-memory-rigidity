"""Exercise the registered private panel with a blocked network and native-shaped fixtures."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlunsplit

from research.build_reuse import canonical, digest
from research.check_feasibility77 import check
from research.feasibility77_replay import feasible
from research.feasibility77_run import DOMAINS, Transport, execute, validate
from rigidity_benchmark.durable_native import NativeArchive
from rigidity_benchmark.feasibility77_pairs import MODEL
from rigidity_benchmark.structure72_request import schema

LOCAL = urlunsplit(("https", "offline.invalid", "", "", ""))


class Offline:
    def __init__(self, root, domain):
        self.root, self.domain = root, domain
        self.time = 1700000000.
        self.n = self.retries = 0
        self.pending = None

    def sleep(self, seconds):
        self.time += seconds

    def send(self, url, body, key, kind):
        check(url.startswith(LOCAL+"/") and key is None and kind == "google", "unexpected sender")
        if self.pending is not None:
            check(self.pending[0] == body and self.time >= self.pending[1]+3, "retry boundary")
            self.pending = None
        elif self.retries < 64:
            status = (429, 500, 502, 503, 504)[self.retries % 5]
            self.retries += 1
            self.pending = (body, self.time)
            return status, {"Retry-After": "2"}, canonical(dict(error=dict(code=status))), None
        self.n += 1
        packet = json.loads(json.loads(body)["contents"][0]["parts"][0]["text"])
        if "historical_facts" in packet:
            check((self.root/"route/suite/both-frozen.json").is_file(), "premature test")
            check(all((self.root/d/"suite/freeze.json").is_file() for d in DOMAINS), "missing domain")
        # Lose the first practice on one side, one test on the other.
        if (self.domain, self.n) in (("route", 7), ("schedule", 283)):
            return None, {}, b"", "RemoteDisconnected"
        name = schema(packet["operation"])["name"]
        if name == "save_workflow":
            args = dict(workflow="Check the time and compare all fees." if self.n != 3 else "")
        else:
            valid = feasible(self.domain, packet["job"])
            args = dict(order=list(sorted(valid)[self.n % len(valid)]))
        fn = dict(functionCall=dict(name=name, args=args))
        result = dict(candidates=[dict(content=dict(parts=[fn]), finishReason="STOP")],
                      responseId=self.domain+str(self.n), modelVersion=MODEL)
        return 200, {}, canonical(result), None


def rehearse(directory, allocations, proofs):
    with TemporaryDirectory(dir=directory, prefix="offline-") as tmp:
        root = Path(tmp)
        clients = {}
        for domain in DOMAINS:
            a = allocations[domain]
            validate(a, proofs[domain])
            stub = Offline(root, domain)
            clients[domain] = Transport(root/domain/"rpc", a, {"google": LOCAL}, {"google": None},
                                        sender=stub.send, clock=lambda x=stub: x.time, sleeper=stub.sleep)
        live = execute(root, allocations, clients, replay=False)
        archives = {d: NativeArchive(root/d/"rpc") for d in DOMAINS}
        counts = execute(root, allocations, archives, replay=True)
        for d, n in (("route", 694), ("schedule", 704)):
            check(counts[d]["first"] == n and counts[d]["unknown"] == 1 and
                  counts[d]["terminal"] == n-1 and counts[d]["retries"] == 64, "replay tally")
            check(live[d] == dict(physical=n+64, retries=64), "billing")
        return dict(counts=counts, frozen=digest((root/"route/suite/both-frozen.json").read_bytes()),
                    real_calls=0, replay=True)
