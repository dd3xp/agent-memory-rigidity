"""Reconstruct decision replies and costs from immutable physical attempt receipts."""

from pathlib import Path

from research import build_reuse as build

from .runner import Reply, load

TRANSIENT_HTTP = {429, 502, 503, 504}


def attempt_status(provider):
    kind = provider.get("error")
    if kind == "http":
        return f"http_{provider.get('status')}"
    return kind or provider.get("status") or "unreported"


class Archive:
    def __init__(self, root: Path):
        self.root = root
        self.slots = set()
        self.attempts = set()

    def __call__(self, request):
        terminal = load(self.root / "results" / f"{request.slot}.json")
        if (terminal["id"], terminal["model"], terminal["request_sha256"]) != (
                request.slot, request.model, request.sha256):
            raise ValueError("The terminal receipt belongs to a different request")
        if request.slot in self.slots:
            raise ValueError("The same paid decision cannot be reconstructed twice")
        provider, seen = {}, []
        for ordinal, name in enumerate(terminal["receipt_paths"], 1):
            if ordinal > 3 or name != f"{request.slot}.attempt-{ordinal}.json" or name in self.attempts:
                raise ValueError("Unexpected or duplicated physical attempt")
            if provider and (provider.get("error") != "http" or provider.get("status") not in TRANSIENT_HTTP):
                raise ValueError("A completed or non-transient request must not be retried")
            path = self.root / "attempts" / name
            attempt = load(path)
            if (attempt["trial"], attempt["ordinal"], attempt["model"], attempt["request_sha256"]) != (
                    request.slot, ordinal, request.model, request.sha256):
                raise ValueError("An attempt does not match the original request bytes")
            provider = attempt["provider"]
            reported = provider.get("usage") or {}
            seen.append({
                "status": attempt_status(provider), "receipt_sha256": build.digest(path.read_bytes()),
                "usage": {"input_tokens": reported.get("input_tokens"), "output_tokens": reported.get("output_tokens"),
                          "reasoning_tokens": (reported.get("output_tokens_details") or {}).get("reasoning_tokens")},
            })
            self.attempts.add(name)
        self.slots.add(request.slot)
        status = terminal["status"]
        if status == "completed":
            if not (provider.get("id") and provider.get("model") == request.model
                    and provider.get("status") == "completed" and not provider.get("error")):
                raise ValueError("The completed provider identity does not verify")
            return Reply(model=provider["model"], status=status, text=provider.get("response"), attempts=tuple(seen),
                         response_id=provider["id"], reported_effort=provider.get("reported_effort"))
        if not provider and status != "not_dispatched":
            raise ValueError("The attempt ledger is missing the terminal provider response")
        return Reply(request.model, status, None, attempts=tuple(seen))

    def complete(self):
        found = {p.stem for p in (self.root / "results").glob("formal-*.json") if p.stem != "formal-000"}
        attempts = {p.name for p in (self.root / "attempts").glob("*.json")}
        if found != self.slots or attempts != self.attempts:
            raise ValueError("The archived physical receipts contain missing or extra decisions")
