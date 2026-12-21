"""Inventory the frozen evaluation-only bank. No authoring rounds run here."""


def verify_checkpoints(locked, rows, decisions, checkpoints):
    """Check identities and content. Matching just the number of files is insufficient."""
    slots = {f"formal-{n:04}" for n in range(3601, 3793)}
    if (set(locked["inputs"]) != slots or len(rows) != len(slots)
            or {r["slot"] for r in rows} != slots):
        raise ValueError("Incomplete assignment")
    if set(checkpoints) != {"locked.json", *(s+".json" for s in slots)} or checkpoints["locked.json"] != locked:
        raise ValueError("Unexpected or missing checkpoint")
    if (len(decisions) != len(rows)
            or {c["slot"]: c["request_sha256"] for c in decisions} != locked["inputs"]):
        raise ValueError("Unbound decisions")
    if any(checkpoints[r["slot"]+".json"] != r for r in rows):
        raise ValueError("Checkpoint differs from report")
    return len(slots)
