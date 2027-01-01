"""Exercise both v78 panels with a native-shaped fixture and a blocked network."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from research.check_feasibility77 import check
from research.feasibility77_confirmation import formal_exclusions
from research.feasibility77_rehearsal import LOCAL, Offline
from research.feasibility77_run import Transport, execute
from research.redistribution78_cohort import DOMAINS, assign, exclusions, proof
from research.redistribution78_validate import validate
from rigidity_benchmark.durable_native import NativeArchive
from rigidity_benchmark.redistribution78_design import FIXTURE_SEED


def rehearse(directory, allocations, proofs):
    """Simulate each retry class, two ambiguous deliveries and a malformed workflow."""
    with TemporaryDirectory(dir=directory, prefix="offline-v78-") as tmp:
        root = Path(tmp)
        clients = {}
        for domain in DOMAINS:
            batch = allocations[domain]
            check(batch["domain"] == domain, "swapped panels")
            validate(batch, proofs[domain])
            stub = Offline(root, domain)
            clients[domain] = Transport(root/domain/"rpc", batch, {"google": LOCAL}, {"google": None},
                                        sender=stub.send, clock=lambda x=stub: x.time, sleeper=stub.sleep)
        sent = execute(root, allocations, clients, replay=False)
        saved = {d: NativeArchive(root/d/"rpc") for d in DOMAINS}
        counts = execute(root, allocations, saved, replay=True)
        for d, n in (("route", 694), ("schedule", 704)):
            check(counts[d]["first"] == n and counts[d]["unknown"] == 1 and
                  counts[d]["terminal"] == n-1 and counts[d]["retries"] == 64, "replay tally")
            check(sent[d] == dict(physical=n+64, retries=64), "billing")
        return dict(counts=counts, frozen=digest((root/"route/suite/both-frozen.json").read_bytes()),
                    real_calls=0, replay=True)


def exercise():
    """Use the first 64 public development histories, never a live or held-out seed."""
    batches, proofs = {}, {}
    for d in DOMAINS:
        prior = formal_exclusions(d)
        batch = assign(d, FIXTURE_SEED, FIXTURE_SEED+"/order", prior)
        check(set(batch["new_signatures"]) <= exclusions(d) - prior, "outside development set")
        batches[d] = batch
        proofs[d] = proof(batch)
        validate(batch, proofs[d], prior=prior)
    return rehearse(None, batches, proofs)


def _deny_network(event, args):
    if event.startswith("socket."):
        raise RuntimeError("Unexpected network access in offline rehearsal")


if __name__ == "__main__":
    sys.addaudithook(_deny_network)
    print(canonical(exercise()).decode("ascii"))
