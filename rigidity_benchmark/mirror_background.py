"""Count naturally occurring two-argument errors on earlier no-workflow decisions."""
from collections import Counter
from csv import DictReader
import json
from pathlib import Path

from .receipt_conflict_control import OUTCOMES


PREVIOUS = ("release-v30-receipt-conflict", "release-v31-receipt-visibility",
            "release-v32-competing-visibility")


def submitted_product(row):
    """Check a live product, irrespective of whether an empty publish was attempted."""
    target, incumbent = int(row["target"]), int(row["incumbent"])
    if target not in range(4) or (target ^ incumbent) not in (1, 2):
        raise ValueError("Expected a one-order mismatch")
    submitted = row["submitted"]
    if not submitted:
        return "absent"
    if row["publication"] != "True" or row["terminal"] != "execute":
        raise ValueError("Unexecuted submission")
    name = {target: "target", incumbent: "repeat", incumbent ^ 3: "opposite",
            target ^ 3: "both_wrong"}[int(submitted)]
    if name == "repeat" and row["executed"] == "1":
        return "direct"
    return name


def background(root):
    """Separate earlier designs and visibility arms. Do not pool or use as a new baseline."""
    out = []
    for study in PREVIOUS:
        with (root / study / "analysis" / "decisions.csv").open(encoding="utf8", newline="") as stream:
            rows = [r for r in DictReader(stream) if r["arm"] == "off"]
        expected = {"shown": 48} if study == PREVIOUS[0] else {"shown": 32, "withheld": 32}
        if (Counter(r.get("display", "shown") for r in rows) != expected
                or len({r["slot"] for r in rows}) != len(rows)):
            raise ValueError("Missing or duplicated no-workflow decisions")
        for display, n in expected.items():
            counts = Counter()
            for row in rows:
                if row.get("display", "shown") != display:
                    continue
                tag = submitted_product(row)
                if tag != row["route"]:
                    raise ValueError("Graph route disagrees with submitted product")
                counts[tag] += 1
            out.append(dict(study=study, display=display, n=n, **{k: counts[k] for k in OUTCOMES}))
    return out


if __name__ == "__main__":
    print(json.dumps(background(Path("research/benchmark-results")), indent=2))
