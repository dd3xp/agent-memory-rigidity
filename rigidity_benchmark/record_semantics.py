"""Ordered record materialization for the prospective applicability study.

This pure domain kernel has no model, file-system, scheduling or transport access.
It is not an executor for the completed price-only studies.
"""

from collections.abc import Iterable, Mapping
from typing import Any

CONTRACTS = frozenset({"latest_state", "visible_events"})


def _checked(record: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the observed record schema without mutating the caller."""
    if set(record) != {"id", "visible", "value"}:
        raise ValueError("Expected exactly id, visible and value")
    if not isinstance(record["id"], str) or not record["id"]:
        raise ValueError("A record needs a nonempty string identity")
    if type(record["visible"]) is not bool:
        raise ValueError("Visibility must be Boolean")
    if type(record["value"]) is not int:
        raise ValueError("Value must be an integer")
    return dict(record)


def materialize(
    base: Iterable[Mapping[str, Any]],
    events: Iterable[Mapping[str, Any]],
    contract: str,
) -> list[dict[str, Any]]:
    """Return the release view under one of two explicit observation contracts.

    latest_state replays every update and then selects visible final records.
    visible_events replays only visible base observations and update events.
    An invisible update is therefore absent from that view, rather than a
    deletion. Explicit deletion is outside this kernel's action schema.
    """
    if contract not in CONTRACTS:
        raise ValueError("Unknown release contract")
    initial = [_checked(record) for record in base]
    updates = [_checked(record) for record in events]
    if len({record["id"] for record in initial}) != len(initial):
        raise ValueError("Base identities must be unique")
    state = {}
    for record in [*initial, *updates]:
        if contract == "latest_state" or record["visible"]:
            state[record["id"]] = record
    return [
        {"id": key, "value": record["value"]}
        for key, record in sorted(state.items())
        if record["visible"]
    ]
