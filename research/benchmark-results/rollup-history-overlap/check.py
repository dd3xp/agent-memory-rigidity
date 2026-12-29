"""Reconcile the anonymous cross-tabs, without access to any individual answer."""
import json
from pathlib import Path


def add(rows):
    return [sum(col) for col in zip(*rows, strict=True)]


def check(counts):
    # Columns are three strict losses, other complete histories, incomplete.
    any_loss = counts["v67_by_v64_any"]
    two = counts["v67_by_v64_two"]
    frequencies = counts["v67_by_number_of_widths"]
    assert len(frequencies) == 4
    assert all(len(r) == 3 for r in [*any_loss, *two, *frequencies])
    assert add(any_loss) == add(two) == add(frequencies) == [8, 21, 3]
    assert [sum(r) for r in any_loss] == [8, 24]
    assert [sum(r) for r in two] == [5, 27]
    assert any_loss == [add(frequencies[1:]), frequencies[0]]
    assert sum(k * sum(r) for k, r in enumerate(frequencies)) == 17
    assert frequencies[3] == [4, 0, 0]
    assert all(a <= b for a, b in zip(two[0], any_loss[0], strict=True))
    for key, repetitions in (("v65_all", 4), ("v65_moved_rows", 2),
                              ("v66_keys_favor_cheap", 2)):
        # Each row counts pairs first, then histories with at least one such pair.
        for row, size in zip(counts[key], (8, 24), strict=True):
            flips, reverse, valid, allocated, affected, eligible, n = row
            assert n == size and allocated == repetitions * n
            assert 0 <= affected <= eligible <= n
            assert affected <= flips <= repetitions * affected
            assert eligible <= valid <= repetitions * eligible
            assert reverse == 0 and flips + reverse <= valid
            assert eligible - affected <= valid - flips
    for part, whole in zip(counts["v65_moved_rows"], counts["v65_all"], strict=True):
        assert all(a <= b for a, b in zip(part, whole, strict=True))
        assert whole[0] - part[0] <= whole[2] - part[2] <= part[3]
    assert sum(row[0] for row in counts["v65_all"]) == 29
    assert sum(row[2] for row in counts["v66_keys_favor_cheap"]) == 40
    for key in ("v67_by_v64_any", "v67_by_v64_two"):
        print(key, [f"{yes}/{yes + other}" for yes, other, missing in counts[key]])
    for key in ("v65_all", "v65_moved_rows", "v66_keys_favor_cheap"):
        print(key, [f"{r[0]}/{r[2]}" for r in counts[key]])
    print("Lower vs upper extremes:", any_loss[0][0], "/ 8 vs",
          any_loss[1][0] + any_loss[1][2], "/ 24")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O so checks are active")
    check(json.loads(Path(__file__).with_name("counts.json").read_bytes()))
