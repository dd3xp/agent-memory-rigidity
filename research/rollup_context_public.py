"""Only v68 aggregate fields, anonymous histograms and explicit data modes."""
import json

from .rollup_context_review import review
from .rollup_scope_public import _keys, _unique


def validate(packet, *, synthetic):
    _keys(packet, ("format", "kind", "data"))
    if type(synthetic) is not bool or packet["format"] != "context-v68":
        raise ValueError("Expected v68 aggregate and an explicit mode")
    if packet["kind"] != ("synthetic" if synthetic else "settled"):
        raise ValueError("Data mode mismatch")
    checked = review(packet["data"])
    if not synthetic and packet["data"]["summary"]["observed"] != 576:
        raise ValueError("Unresolved decisions are ineligible for a full release")
    return checked


def encode(data, *, synthetic):
    packet = dict(format="context-v68", kind="synthetic" if synthetic else "settled", data=data)
    validate(packet, synthetic=synthetic)
    return (json.dumps(packet, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf8")


def decode(raw, *, synthetic):
    packet = json.loads(raw, object_pairs_hook=_unique)
    validate(packet, synthetic=synthetic)
    return packet
