"""Descriptive last-decision comparisons on v18. No additional discovery tests."""
from collections import Counter
from itertools import product
import json
from pathlib import Path


def contrast(states, paths, review):
    keep, withdraw = ("keep_" + review, "withdraw_" + review)
    diff = Counter()
    wins = Counter()
    losses = Counter()
    histories = Counter()
    for row in states:
        pair = paths[row["folder"]]
        before, after = pair[keep], pair[withdraw]
        for key in (keep, withdraw):
            if row[key]["corrected_and_delivered"] != pair[key]["primary"]:
                raise ValueError("Different primary scores")
        delta = after["primary"] - before["primary"]
        diff[delta] += 1
        histories[row["block"]] += delta
        if delta > 0:
            wins[before["path"]] += 1
        if delta < 0:
            losses[after["path"]] += 1
    return dict(n=len(states), wins=diff[1], losses=diff[-1], tied=diff[0],
                withdrawal_wins_by_keep_path=wins, withdrawal_losses_by_withdraw_path=losses,
                net_by_history=dict(sorted(histories.items())))


def describe(source):
    def read(name):
        return json.loads((source / name).read_bytes())

    paths = read("audit/check.json")["by_candidate"]
    rows = read("analysis/assignments.json")
    ledger = read("model-decisions.json")
    folders = {r["folder"] for r in rows}
    if (len(folders) != len(rows) or len(rows) != 111 or set(paths) != folders
            or len(ledger) != 444 or len({r["slot"] for r in ledger}) != 444
            or {(r["folder"], r["arm"]) for r in ledger} != set(product(folders, paths[rows[0]["folder"]]))):
        raise ValueError("Incomplete v18 data")
    wrong = [r for r in rows if r["candidate"] == "wrong"]
    if len(wrong) != 55 or len({r["block"] for r in wrong}) != 8:
        raise ValueError("Unexpected v18 cases")
    retry = {r["folder"] for r in ledger if len(r["physical_attempts"]) > 1}
    without = [r for r in wrong if r["folder"] not in retry]
    menus = {}
    for panel, width in sorted({(r["panel"], r["level"]) for r in wrong}):
        group = [r for r in wrong if (r["panel"], r["level"]) == (panel, width)]
        menus[f"{panel}-{width}"] = dict(n=len(group), **{
            arm: sum(r[arm]["corrected_and_delivered"] for r in group)
            for arm in paths[group[0]["folder"]]})
    return dict(withdrawal={k: contrast(wrong, paths, k) for k in ("masked", "shown")},
                by_menu=menus,
                excluding_any_retried_arm=dict(
                    n=len(without), net_review_keep=sum(
                        r["keep_shown"]["corrected_and_delivered"]
                        - r["keep_masked"]["corrected_and_delivered"] for r in without)))


if __name__ == "__main__":
    print(json.dumps(describe(Path(__file__).resolve().parents[1]), indent=2, sort_keys=True))
