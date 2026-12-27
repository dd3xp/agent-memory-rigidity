"""Post hoc check on the 20-label cells with both dispatch and correction present.

Only grouped counts are emitted. Rebuilding them needs verified traces. Running
this module alone checks their consistency with the original public cells.
"""

from collections import Counter
import json
from pathlib import Path


def correction_check(plan, report):
    """Count mismatched box sets, never returning box labels, personal text or IDs."""
    assert __debug__
    assert sum(e["admitted"] for e in report["enrollment"]) >= 2
    target_stats = []
    for changed in (False, True):
        out = []
        eligible = [r for r in report["rows"] if r["entries"] == 20 and r["changed"] == changed]
        pairs = {}
        for row in eligible:
            pairs.setdefault(row["scene"], {})[row["arm"]] = row

        assert len(pairs)*2 == len(eligible) and len(pairs) in (8, 12)
        for arm in ("procedure", "facts"):
            other = "facts" if arm == "procedure" else "procedure"
            counts = Counter({k: 0 for k in ("valid_fixes", "wrong", "wrong_after_optimal", "missed", "extra",
                                             "only_missed", "only_extra", "mixed", "old_fix", "prior_target_fix",
                                             "same_move_wrong", "same_move_other_delivered")})
            histories = set()
            identical = 0
            for pair in pairs.values():
                r, peer = pair[arm], pair[other]
                assert r["initial"] == peer["initial"] and r["target"] == peer["target"]
                x, y = r["outcome"], peer["outcome"]
                a, b = r["routes"][x["relay"]], peer["routes"][y["relay"]]
                identical += int(a == b)
                assert x["repair"] is not None and y["repair"] is not None
                counts["valid_fixes"] += 1
                need = set(r["initial"]) ^ set(a) ^ set(r["target"])
                fix = set(x["repair"])
                assert x["delivered"] == (need == fix)
                if x["delivered"]:
                    continue
                histories.add(r["owner"])
                counts["wrong"] += 1
                counts["wrong_after_optimal"] += int(len(need) == 2)
                counts["same_move_wrong"] += int(a == b)
                counts["same_move_other_delivered"] += int(a == b and y["delivered"])
                counts["missed"] += len(need-fix)
                counts["extra"] += len(fix-need)
                counts["only_missed" if fix < need else "only_extra" if need < fix else "mixed"] += 1
                group = plan["schedule"][r["owner"]-1]
                first = group["practice"][0]
                past = set(first["initial"]) ^ set(first["target"])
                counts["old_fix"] += int(fix == (past ^ set(group["old"])))
                counts["prior_target_fix"] += int(changed and fix == (past ^ set(a)))
            out.append(dict(counts, histories_with_error=len(histories), same_transfer=identical))
        target_stats.append(dict(changed=changed, procedure=out[0], facts=out[1]))
    return target_stats


def verify(data, stats):
    assert __debug__
    arms = ("procedure", "facts")
    assert len(data) == 2 and stats["admissions"] in (2, 3)
    for changed, row in zip((False, True), data, strict=True):
        assert row["changed"] is changed and set(row) == {"changed", *arms}
        cells = [r for r in stats["cells"] if r["changed"] == changed and r["entries"] == 20]
        assert len(cells) == 4
        n = sum(r["n"] for r in cells)
        assert n == 4*stats["admissions"]
        assert row["facts"]["same_transfer"] == row["procedure"]["same_transfer"]
        for arm, other in (arms, arms[::-1]):
            def total(key):
                return sum(r[arm][key] for r in cells)

            a = row[arm]
            assert set(a) == set(("valid_fixes wrong wrong_after_optimal missed extra only_missed only_extra "
                                 "mixed old_fix prior_target_fix same_move_wrong same_move_other_delivered "
                                 "histories_with_error same_transfer").split())
            assert all(type(x) is int and x >= 0 for x in a.values())
            assert a["valid_fixes"] == total("valid") == n
            assert a["wrong"] == total("wrong_fix") == n-total("delivered")
            assert a["wrong"] == a["only_missed"]+a["only_extra"]+a["mixed"]
            assert a["wrong_after_optimal"] == total("best_route")-total("optimal")
            assert a["only_missed"]+a["mixed"] <= a["missed"] <= 8*a["wrong"]
            assert a["only_extra"]+a["mixed"] <= a["extra"] <= 10*a["wrong"]
            # Minimum bill after each dispatch minus actual work equals the
            # omitted boxes minus spurious boxes, even on rejected orders.
            needed = 4*n+total("regret")
            assert needed-total("work")-total("failed_work") == a["missed"]-a["extra"]
            h = a["histories_with_error"]
            assert h <= min(a["wrong"], stats["admissions"]) and a["wrong"] <= 4*h
            assert a["same_move_other_delivered"] <= sum(r[other]["only"] for r in cells)
            assert a["same_move_other_delivered"] <= a["same_move_wrong"] <= a["wrong"]
            assert a["same_move_wrong"] <= a["same_transfer"] <= n
            assert a["wrong"]-a["same_move_wrong"] <= n-a["same_transfer"]
            assert total("stale") <= a["old_fix"] <= a["wrong"]
            assert a["prior_target_fix"] <= a["wrong"]*changed
            if total("best_route") == n == sum(r[other]["best_route"] for r in cells):
                assert a["same_transfer"] == n
            if total("old") == n:
                assert a["old_fix"] == total("stale")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    here = Path(__file__).resolve().parent
    verify(json.loads((here/"repair-diagnostic.json").read_bytes()), json.loads((here/"aggregates.json").read_bytes()))
    print("Grouped repair totals agree with registered dispatch, cost and delivery counts.")
