"""One-use guard for the original v64 main31 positions without any prior send.

The caller must authenticate the parent, enforce both process/lock boundaries,
use a distinct child directory and authorize the exact frozen budget and route.
No default transport, credential reader, remote access or launch command here.
"""

import json
import time

from research.build_reuse import canonical, digest
from .awm64_design import allowed_slots
from .awm64_interrupted import schedule
from .awm64_join import LANE, MODEL, ORIGINAL, _binding, _physical
from .awm64_ledger import check
from .awm64_trial import bounded_sender, heldout
from .cross_model import save_same
from .durable_native import DurableNative, InfrastructurePause
from .openness47_score import verify
from .price44_trial import decide


def boundary(plan, parent):
    """Recheck original order, census, absence of overlaps and all request bytes."""
    binding = _binding(parent, plan)
    _, previous = _physical(parent)
    slots = parent.partition["unopened"]
    frozen = json.loads(parent.read("suite/main31/freeze.json"))["requests"]
    manifest = dict(binding=binding, lane=LANE, evaluations=len(slots),
                    prior_answers=len(previous), physical_left=binding["budget"]["lane_physical_left"],
                    ordered_inputs=digest(canonical([[s, frozen[s]] for s in slots])))
    check(len(slots) == ORIGINAL["unopened"] and len(set(frozen[s] for s in slots)) == len(slots)
          and manifest["physical_left"] >= len(slots), "Unsupported reopened roster")
    return manifest


class _RestrictedNative(DurableNative):
    """One logical decision at a time. Reserve an attempt for every future job."""

    def __init__(self, root, allowed, route, key, sender, clock, sleep, remaining):
        self.spent = 0
        self.limit = remaining
        self.completed = 0
        self.expected = None
        self.schedule = iter(allowed)
        self.delegate = bounded_sender(sender, LANE)
        super().__init__(root, allowed, {"google": route}, {"google": key},
                         sender=self._send, clock=clock, sleeper=sleep)

    def _wait(self, kind, earliest, first):
        # Stop before writing an intent for a request we cannot afford.
        if self.spent + len(self.allowed) - self.completed > self.limit:
            raise InfrastructurePause("No remaining retry allowance")
        super()._wait(kind, earliest, first)

    def _send(self, url, body, key, kind):
        check(self.expected == (url, digest(body)) and kind == "google"
              and self.spent < self.limit, "Changed route, payload or budget")
        self.spent += 1
        return self.delegate(url, body, key, kind)

    def __call__(self, request):
        check(self.expected is None and next(self.schedule, None) == request.slot
              and request.model == MODEL, "Unexpected decision or re-entry")
        self.expected = (self.routes["google"] + request.path, request.payload_sha256)
        original_spent = self.spent
        answer = super().__call__(request)
        check(self.spent > original_spent, "Reused terminal")
        self.expected = None
        self.completed += 1
        return answer


def run_once(root, plan, parent, expected, *, route, key, sender, clock=time.time, sleep=time.sleep):
    """Consume exactly the authenticated suffix, stopping immediately on any new incident."""
    check(canonical(boundary(plan, parent)) == canonical(expected), "Different continuation plan")
    check(route.startswith("https://") and key and callable(sender), "Missing authorized transport")
    check(clock() > parent.closed_unix and root.is_dir() and not root.is_symlink(),
          "Invalid extension boundary")
    for item in ("requests", "results", "attempts", "suite", "operator-request-repair-v1.json"):
        check(not (root/item).exists() and not (root/item).is_symlink(), "Existing ledger or repair")
    slots = parent.partition["unopened"]
    original = allowed_slots(plan)
    allowed = {s: original[s] for s in slots}
    check(all(a["lane"] == LANE and a["model"] == MODEL and a["phase"] == "evaluation"
              for a in allowed.values()), "Outside original allocation")
    groups = plan[LANE]
    frozen = json.loads(parent.read("suite/main31/freeze.json"))["requests"]
    historical = [json.loads(parent.read(f"suite/main31/history-{g['owner']:02}.json")) for g in groups]
    histories = {h["owner"]: h for h in historical}
    check(digest(canonical(historical)) == json.loads(parent.read("suite/main31/freeze.json"))["histories"]
          and digest(canonical([[s, frozen[s]] for s in slots])) == expected["ordered_inputs"],
          "History or frozen order changed")
    _, seen = _physical(parent)
    # Exclusive claim survives every exit. This adapter never resumes in place.
    (root/"suite").mkdir()
    folder = root/"suite"/LANE
    save_same(folder/"binding.json", expected["binding"])
    adapter = _RestrictedNative(root, allowed, route, key, sender, clock, sleep, expected["physical_left"])
    for slot, (g, item) in zip(slots, list(schedule(groups))[8:], strict=True):
        req, _ = heldout(g, histories[g["owner"]], item, MODEL)
        check(req.slot == slot and req.sha256 == frozen[slot] and clock() > parent.closed_unix,
              "Request differs from frozen suffix")
        calls = []
        result = decide(adapter, req, calls)
        verify(result, req.content["job"])
        call, = calls
        check(call["response_id"] and call["response_id"] not in seen, "Duplicate provider result")
        seen.add(call["response_id"])
        save_same(folder/(slot+".json"), dict(owner=g["owner"], slot=slot, result=result))
    check(adapter.completed == ORIGINAL["unopened"] and adapter.spent <= expected["physical_left"],
          "Incorrect terminal accounting")
    return dict(evaluations=adapter.completed, attempts=adapter.spent, parent_unknown=1, complete_batch=False)
