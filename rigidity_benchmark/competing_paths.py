"""How much of the signed change could come from different publication rates?"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path

from .competing_public import restore
from .competing_measures import path_pairs
from .runner import load, save


def profile(rows, stats):
    """All denominators are retained. No new assignment test on selected publications."""
    by_scene = defaultdict(dict)
    for pair in path_pairs(stats["scenes"], rows):
        key = pair["block"], pair["target"], pair["width"]
        by_scene[key][pair["before"], pair["after"]] = pair
    if len(by_scene) != len(stats["scenes"]):
        raise ValueError("Expected exactly one decision per scene and arm")
    entries = []
    work = defaultdict(Counter)
    reference = defaultdict(Counter)
    for s in stats["scenes"]:
        key = s["block"], s["target"], s["width"]
        pairs = by_scene[key]
        ew = pairs["east", "west"]
        x, y = ew["old"], ew["new"]
        missing = (x == "no_product") + (y == "no_product")
        category = ("no_publications" if missing == 2 else "one_publication" if missing
                    else "two_fixed_path" if ew["fixed_path"] else "two_other_paths")
        anchor = s["none"]["product"]
        d = int(x == "east") - int(x == "west") + int(y == "west") - int(y == "east")
        if d != s["delta"] or abs(d) > 2-missing:
            raise ValueError("Reclassified submissions disagree with signed contrast")
        both = d == 2
        if d in (-2, 2) and ew["changed_arguments"] != 2:
            raise ValueError("East and West alternatives differ in both order parameters")
        stable = s["matched"]["delivered"]
        triple = both and stable and all(pairs["matched", k]["fixed_path"] for k in ("east", "west"))
        displaced = both and s["none"]["delivered"]
        same_baseline = displaced and all(pairs["none", k]["fixed_path"] for k in ("east", "west"))
        if (triple or same_baseline) and not ew["fixed_path"]:
            raise ValueError("Nontransitive common path")
        item = dict(block=key[0], target=key[1], width=key[2], category=category,
                    baseline=anchor, matched_delivery=stable, east=x, west=y, delta=d,
                    two_source_matches=both, matched_triple=triple,
                    both_displaced_baseline=displaced, baseline_triple=same_baseline,
                    slots={k: s[k]["slot"] for k in ("none", "matched", "east", "west", "both")})
        entries.append(item)
        increments = dict(scenes=1, net=d, positives=int(d > 0), negatives=int(d < 0),
                          double_matches=int(both), double_reversals=int(d == -2),
                          matched_triples=int(triple), baseline_displaced=int(displaced),
                          baseline_triples=int(same_baseline))
        work[category].update(increments)
        reference[anchor].update(increments)
    n = len(entries)
    posted = work["two_fixed_path"]["scenes"] + work["two_other_paths"]["scenes"]
    one = work["one_publication"]["scenes"]
    zero = work["no_publications"]["scenes"]
    net = stats["registered"]["net"]
    joint = work["two_fixed_path"]["net"] + work["two_other_paths"]["net"]
    if one+zero+posted != n or joint+work["one_publication"]["net"] != net:
        raise ValueError("Publication accounting discrepancy")
    # Each singly observed publication can contribute at most one signed unit.
    # Hold actual double publications fixed and vary the sign of every single.
    return dict(scenes=n, net=net, denominator=2*n, both_published=posted, one_published=one,
                neither_published=zero, observed_double_publication_net=joint,
                single_contribution_range=[-one, one], net_if_single_signs_varied=[joint-one, joint+one],
                by_publication={k: dict(v) for k, v in work.items()},
                by_baseline={k: dict(v) for k, v in reference.items()}, cases=entries)


def derive(source):
    rows, stats, _ = restore(load(source/"plan.json"), load(source/"actions.json"),
                             load(source/"model-decisions.json"))
    return profile(rows, stats)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, derive(args.source))
