"""Restore a file-only archive's empty result directory in a fresh v75 extraction."""
from hashlib import sha256
import json


def restore_third_results(third, expected_digest):
    """Only the interrupted third segment has one attempt and no result.

    Check the complete file roster against the pre-continuation commitment.
    No result file may be added, removed or synthesized.
    """
    items = list(third.rglob("*"))
    if third.is_symlink() or any(p.is_symlink() for p in items):
        raise ValueError("Not a fresh extraction")
    roster = {p.relative_to(third).as_posix(): sha256(p.read_bytes()).hexdigest()
              for p in items if p.is_file()}
    expected = {"suite/boundary.json", "rpc/requests/formal-0514.body", "rpc/requests/formal-0514.json"}
    expected.update("rpc/attempts/formal-0514.attempt-1." + ext
                    for ext in ("started", "json", "response"))
    encoded = json.dumps(roster, sort_keys=True, separators=(",", ":")).encode()
    if set(roster) != expected or sha256(encoded).hexdigest() != expected_digest:
        raise ValueError("Unexpected third-segment evidence")
    if roster["rpc/attempts/formal-0514.attempt-1.response"] != sha256(b"").hexdigest():
        raise ValueError("Nonempty third-segment response")
    out = third / "rpc/results"
    if not out.exists():
        out.mkdir()
    if not out.is_dir() or any(out.iterdir()):
        raise ValueError("Expected an empty results directory")
