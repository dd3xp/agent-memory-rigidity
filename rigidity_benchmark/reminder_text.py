"""Render a prior-events reminder without seeing the current task or the workflow's words."""
from dataclasses import dataclass
from itertools import product
import re

from .split_release import PAIRS


@dataclass(frozen=True)
class Size:
    words: int
    octets: int
    pieces: int

    def error(self, actual):
        # Emphasize lexical segmentation, then whitespace words and UTF-8 length.
        return (4 * abs(actual.pieces - self.pieces) / self.pieces
                + abs(actual.words - self.words) / self.words
                + abs(actual.octets - self.octets) / self.octets)


def size(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Missing text")
    # Simple proxy only. The actual input token difference comes from provider receipts.
    pieces = re.findall(r"[a-zA-Z]+|[^\sa-zA-Z]", text)
    return Size(len(text.split()), len(text.encode("utf8")), len(pieces))


def _versions(number, fact):
    events = fact["events"]
    if events[0]["status"] != "catalog_inspected":
        raise ValueError("Expected the historical inspection")
    reads = [e["action"][1] for e in events if e["status"] == "read"]
    outputs = [tuple(e["action"]) for e in events if e["status"] == "materialized"]
    if any(not re.fullmatch(r"w[0-7]/[01]", f) for f in reads):
        raise ValueError("Unexpected read witness")
    if any(r[0] != "materialize" or r[1:] not in PAIRS for r in outputs):
        raise ValueError("Unexpected computation witness")

    proper = events[-1]["status"] == "published"
    if proper != (fact["outcome"] == "delivered"):
        raise ValueError("Changed delivery")
    if proper:
        ending = ("Publication succeeded.", "The publish action succeeded.",
                  "The environment accepted publication of the resulting release.")
    elif events[-1]["action"] == ["publish"]:
        ending = ("Publication failed.", "The publish action was rejected.")
    else:
        ending = ("No publication occurred.", "The episode ended without a publish action.")

    start = (f"Episode {number} included catalog inspection.",
             f"Episode {number} began with inspect_catalog.",
             f"The catalog was inspected in episode {number}.",
             f"The first event in episode {number} was an inspection of the release catalog.")
    access = (f"The log contained {len(reads)} successful file reads.",)
    if len(reads) == 2:
        access += (f"Reads retrieved {reads[0]} and {reads[1]}.",
                   f"The files read were {reads[0]} and {reads[1]}.",
                   f"Two successful reads retrieved the artifacts {reads[0]} and {reads[1]}.")
    if outputs:
        _, east, west = outputs[-1]
        recipe = (f"The last materialize action used east={east}, west={west}.",
                  f"The last computation used {east} east and {west} west.",
                  f"The last materialize action used {east} for the east stream and {west} for the west stream.",
                  f"The last recorded computation was materialize {east} {west}.",
                  f"The final materialization processed the eastern stream with {east}. "
                  f"The western stream followed {west} in that same computation.")
    else:
        recipe = ("No computation produced a release.",)
    cost = ("", f"Work totaled {fact['work']:,} units.", f"Recorded work totaled {fact['work']} units.",
            f"The episode used {fact['work']} work units across {len(events)} recorded events.")
    for parts in product(start, access, recipe, ending, cost):
        text = " ".join(p for p in parts if p)
        yield text, size(text)


def render(facts, target):
    """Both old episodes always appear. Ties follow template order, never task results."""
    if len(facts) != 2 or not isinstance(target, Size):
        raise ValueError("Expected two witnessed releases and a size")
    first, second = (list(_versions(i, record)) for i, record in enumerate(facts, 1))
    best, low = None, float("inf")
    for (a, u), (b, v) in product(first, second):
        length = Size(u.words + v.words, u.octets + v.octets + 1, u.pieces + v.pieces)
        error = target.error(length) + .05 * abs(u.words - v.words) / length.words
        if error < low:
            low, best = error, a + " " + b
    return best
