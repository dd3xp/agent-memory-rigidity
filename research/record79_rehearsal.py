"""Test v79 writer substitution, response retention and independent caps with no endpoint."""
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import digest
from research.check_feasibility77 import check
from research.feasibility77_rehearsal import LOCAL, Offline
from research.feasibility77_run import DOMAINS, Transport
from research.record79_run import execute
from research.redistribution78_validate import validate
from rigidity_benchmark.durable_native import NativeArchive


def rehearse(directory, allocations, proofs, instruction):
    with TemporaryDirectory(dir=directory, prefix="offline-v79-") as tmp:
        root = Path(tmp)
        clients = {}
        for domain in DOMAINS:
            batch = allocations[domain]
            check(batch["domain"] == domain, "swapped panels")
            validate(batch, proofs[domain])
            stub = Offline(root, domain)
            clients[domain] = Transport(root/domain/"rpc", batch, {"google": LOCAL}, {"google": None},
                                        sender=stub.send, clock=lambda x=stub: x.time, sleeper=stub.sleep)
        sent = execute(root, allocations, clients, replay=False, instruction=instruction)
        saved = {d: NativeArchive(root/d/"rpc") for d in DOMAINS}
        counts = execute(root, allocations, saved, replay=True, instruction=instruction)
        for d, n in (("route", 694), ("schedule", 704)):
            check(counts[d]["first"] == n and counts[d]["unknown"] == 1 and
                  counts[d]["terminal"] == n-1 and counts[d]["retries"] == 64, "replay tally")
            check(sent[d] == dict(physical=n+64, retries=64), "billing")
        return dict(counts=counts, frozen=digest((root/"route/suite/both-frozen.json").read_bytes()),
                    real_calls=0, replay=True)
