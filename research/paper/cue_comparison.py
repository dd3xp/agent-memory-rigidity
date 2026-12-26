"""Recompute finite controls offline. Count scenes separately from observed decisions."""

from collections import defaultdict

from .acquisition_roles import encode, require
from .cue_inputs import DATA, all_panels
from .cue_policies import compatible_products, one_example, predictions, renamed_predictions


def assess(example, choice):
    if choice is None:
        return None
    return example.certificate.options[choice]


def contrast(run, prediction, observed):
    """A missing decision and an abstention never establish agreement."""
    submitted = observed.published is not None
    delivered = observed.checked.outcome == 0
    agreed = bool(submitted and prediction is not None and prediction == observed.published)
    identical = bool(agreed and observed.commands == run.commands and observed.costs == run.costs
                     and observed.catalog == run.catalog)
    return dict(decisions=1, predictions=int(prediction is not None),
                delivered=int(delivered), wrong=int(submitted and not delivered),
                no_product=int(not submitted), product_match=int(agreed),
                matched_delivery=int(agreed and delivered), matched_error=int(agreed and not delivered),
                path_match=int(identical))


def add(total, pieces):
    for key, value in pieces.items():
        total[key] = total.get(key, 0) + value


def summarize(group):
    policy, observed, permutations = defaultdict(dict), defaultdict(dict), defaultdict(dict)
    for panel in group:
        choices = predictions(panel.screen)
        if panel.screen.successes:
            identified = compatible_products(panel.screen, (0, 1))
            require(identified == {one_example(panel.screen)}, "Binary identification changed")
        for name, guess in choices.items():
            run = assess(panel, guess)
            add(policy[name], dict(scenes=1, answered=int(run is not None),
                                   abstain=int(run is None), accepted=int(bool(run and run.delivered)),
                                   rejected=int(bool(run and not run.delivered)),
                                   total_work_if_answered=run.work if run else 0))
            for role, actual in panel.actual.items():
                row = contrast(run, guess, actual)
                for arm in ("all", role):
                    add(observed[name, arm], row)
        for view_swap, operand_swap, decoded in renamed_predictions(panel.screen):
            for name, guess in decoded.items():
                run = assess(panel, guess)
                if name not in ("same_rank", "reverse_rank"):
                    require(guess == choices[name], "Name-sensitive demonstration match")
                add(permutations[view_swap, operand_swap, name], dict(
                    scenes=1, answered=int(run is not None), accepted=int(bool(run and run.delivered)),
                    changed_prediction=int(guess != choices[name])))
    return policy, observed, permutations


def matched(panels):
    """Reuse the v35 post-hoc strata. Report all positions before any restriction."""
    masks = {p.scene: p for p in panels if p.version == 35 and p.mode == "masked"}
    full = {p.scene: p for p in panels if p.version == 35 and p.mode == "full"}
    require(masks.keys() == full.keys() and len(masks) == 16, "Incomplete records")
    groups = defaultdict(dict)
    for scene, a in masks.items():
        b = full[scene]
        require(a.certificate == b.certificate, "Different menu or requested label")
        for arm, side in (("east", 2), ("west", 1)):
            before, after, ref0, ref1 = (p.actual[role].checked for role in (arm, "fixed_history")
                                         for p in (a, b))
            require(before.writer == after.writer and before.writer and not ref0.writer and not ref1.writer,
                    "Changed old author or missing comparison")
            hit = before.outcome == side and after.outcome == 0
            same = (ref0.outcome == ref1.outcome == 0 and before.route is not None
                    and before.route == after.route == ref0.route == ref1.route)
            strata = {"all": True, "old_to_correct": hit, "four_paths": same,
                      "four_paths_old_to_correct": same and hit}
            for panel in (a, b):
                for name, guess in predictions(panel.screen).items():
                    row = contrast(assess(panel, guess), guess, panel.actual[arm])
                    for group, keep in strata.items():
                        if keep:
                            add(groups[group, panel.mode, name], row)
    for group, count in (("all", 32), ("old_to_correct", 5),
                         ("four_paths", 20), ("four_paths_old_to_correct", 4)):
        for mode in ("masked", "full"):
            require(groups[group, mode, "same_rank"]["decisions"] == count, "Stratum changed")
    return [dict(stratum=g, mode=m, policy=k, **r) for (g, m, k), r in sorted(groups.items())]


def tables(panels):
    grouped = defaultdict(list)
    for panel in panels:
        grouped[panel.version, panel.mode].append(panel)
    sizes = {(34, "full"): 32, (35, "empty"): 16, (35, "masked"): 16,
             (35, "full"): 16, (36, "paired"): 32}
    require({k: len(v) for k, v in grouped.items()} == sizes, "Wrong panel sizes")
    policies, actual, renamed = [], [], []
    for (version, mode) in sizes:
        common = dict(version=version, mode=mode)
        summary, observed, permutations = summarize(grouped[version, mode])
        policies.extend(dict(**common, policy=k, **row) for k, row in summary.items())
        actual.extend(dict(**common, policy=k, role=arm, **row)
                      for (k, arm), row in sorted(observed.items()))
        renamed.extend(dict(**common, views_reversed=i, operands_reversed=j, policy=k, **row)
                       for (i, j, k), row in sorted(permutations.items()))
    return {"policies.csv": policies, "observed.csv": actual,
            "matched.csv": matched(panels), "renaming.csv": renamed}


def check():
    for name, rows in tables(all_panels()).items():
        require(encode(rows) == (DATA / name).read_bytes(), "Mismatch in " + name)


if __name__ == "__main__":
    check()
    print("Verified 80 distinct scenes, 320 file/graph controls, 448 recorded decisions.")
    print("Computed controls only. No model decisions collected under renamed symbols.")
