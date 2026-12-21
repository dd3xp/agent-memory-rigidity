"""Secondary descriptions of the fixed mirror experiment. Only one primary test."""
from collections import Counter, defaultdict

from .mirror_correction import ARMS
from .receipt_conflict_control import OUTCOMES


def _counts(rows):
    return dict(n=len(rows), delivered=sum(r["delivered"] for r in rows),
                efficient=sum(r["efficient"] for r in rows),
                submitted=sum(r["publication"] and r["submitted"] is not None for r in rows),
                methods=Counter(r["last_method"] or "none" for r in rows),
                first_sites=Counter(r["first_site"] or "none" for r in rows),
                last_sites=Counter(r["last_site"] or "none" for r in rows),
                steps=sum(r["executed"] for r in rows), work=sum(r["work"] for r in rows),
                total=sum(r["total"] for r in rows),
                routes={label: sum(r["route"] == label for r in rows) for label in sorted(OUTCOMES)})


def _contrast(units, arm, commands, include_cases):
    """Compare unique paired publications. Missing products never count as order changes."""
    counts = Counter()
    matrix = {r: Counter() for r in sorted(OUTCOMES)}
    changes = []
    for u in units:
        base, other = u["off"], u[arm]
        a, b = base["route"], other["route"]
        matrix[a][b] += 1
        before, after = (commands[r["slot"]] or [] for r in (base, other))
        both_final = all(r["last_method"] and r["submitted"] is not None for r in (base, other))
        # Hold even redundant intermediate actions and final method constant.
        same_route = (both_final and before[:-2] == after[:-2] and before[-1] == after[-1] == "publish"
                      and base["last_method"] == other["last_method"])
        if same_route and base["work"] != other["work"]:
            raise ValueError("An identical read and processing prefix has incompatible charges")
        changed = both_final and base["submitted"] != other["submitted"]
        exact = "both_wrong"
        lost, gained = a == "target" and b != "target", a != "target" and b == "target"
        counts.update(n=1, lost=lost, rescued=gained, net_delivery=int(gained)-int(lost),
                      exact_added=a != exact and b == exact, exact_removed=a == exact and b != exact,
                      exact_net=int(b == exact)-int(a == exact),
                      processed_and_submitted_both=both_final,
                      same_read_route_and_method=same_route, different_orders=changed,
                      parameter_only=changed and same_route,
                      loss_parameter_only=lost and same_route, rescue_parameter_only=gained and same_route,
                      site_changed=both_final and base["last_site"] != other["last_site"],
                      method_changed=both_final and base["last_method"] != other["last_method"],
                      delta_work=other["work"]-base["work"])
        if include_cases and (a != b or before != after):
            changes.append(dict(scene=base["scene"], off=base["slot"], other=other["slot"],
                                writer=other["writer"], width=other["width"], before=a, after=b,
                                identical_route=same_route, delta_work=other["work"]-base["work"]))
    if include_cases:
        return dict(**counts, transitions=matrix, changes=changes)
    return dict(counts)


def mirrors(units, registered):
    """Separate natural shared answers from author-specific matches in the mirror."""
    mapping = {(u["off"]["panel"], u["off"]["width"], u["off"]["mirror_side"]): u for u in units}
    controls, notes = [], []
    for panel, width, side in sorted(mapping):
        stable = mapping[panel, width, side]
        changed = mapping[panel, width, 1-side]
        a, b = stable["off"], changed["off"]
        c, d = stable["current"], changed["stale"]
        if ((a["target"] ^ b["target"]) != 3 or a["incumbent"] != b["incumbent"]
                or c["writer"] != d["writer"]):
            raise ValueError("Unpaired author, goal or rejected order")
        if side == 0:
            controls.append(dict(panel=panel, width=width, first=a["route"], second=b["route"],
                                 both_correct=a["delivered"] and b["delivered"],
                                 same_product=a["submitted"] is not None and a["submitted"] == b["submitted"],
                                 any_missing=a["submitted"] is None or b["submitted"] is None))
        opportunity = not a["delivered"] and b["delivered"]
        matches = c["submitted"] == d["submitted"] == a["target"]
        notes.append(dict(panel=panel, width=width, author=c["writer"], old_order=a["target"],
                          off_stable=a["slot"], off_changed=b["slot"], current=c["slot"], stale=d["slot"],
                          off_stable_route=a["route"], off_changed_route=b["route"],
                          current_route=c["route"], stale_route=d["route"],
                          opportunity=opportunity, both_match_author=matches,
                          stale_loss_to_old=b["delivered"] and d["submitted"] == a["target"],
                          stable_rescue=not a["delivered"] and c["delivered"],
                          reversal=opportunity and matches))
    control_counts = {k: sum(x[k] for x in controls) for k in ("both_correct", "same_product", "any_missing")}
    note_counts = {k: sum(x[k] for x in notes) for k in
                   ("both_match_author", "opportunity", "reversal", "stale_loss_to_old", "stable_rescue")}
    if (len(controls) != registered["mirror_pairs"]
            or any(note_counts[k] != registered[k] for k in ("opportunity", "reversal"))
            or note_counts["stale_loss_to_old"] != registered["primary"]["correct_to_old"]):
        raise ValueError("Absolute product crossover disagrees with the protocol")
    return dict(control_pairs=len(controls), controls=controls, control_counts=control_counts,
                author_pairs=len(notes), authors=notes, author_counts=note_counts)


def stratify(items, stats, rows):
    groups = defaultdict(dict)
    commands = {r["slot"]: r["commands"] for r in rows}
    for row in items:
        groups[row["scene"]][row["arm"]] = row
    if (len(groups) != 8 * stats["eligible"] or len(items) != 3*len(groups)
            or any(set(u) != set(ARMS) for u in groups.values())):
        raise ValueError("Unexpected roster in secondary measures")
    if not groups:
        return dict(eligible=0, comparisons=None)

    def aggregate(units, full=False):
        return dict(arms={a: _counts([u[a] for u in units]) for a in ARMS},
                    comparisons={a: _contrast(units, a, commands, full) for a in ("current", "stale")})

    units = list(groups.values())
    result = aggregate(units, True)
    for k in ("panel", "width", "writer", "side", "target", "position"):
        subsets = defaultdict(list)
        for u in units:
            subsets[str(u["stale"][k])].append(u)
        key = "stale_" + k if k in ("writer", "position") else k
        result["by_" + key] = {v: aggregate(group) for v, group in sorted(subsets.items())}
        if k in ("panel", "writer"):
            result["omitted_" + key] = {
                v: _contrast([u for u in units if str(u["stale"][k]) != v], "stale", commands, False)
                for v in sorted(subsets) if len(subsets[v]) < len(units)}
    primary = stats["registered"]["primary"]
    stale = result["comparisons"]["stale"]
    if any(stale[x] != primary[y] for x, y in (("n", "n"), ("exact_net", "old_shift"),
                                               ("exact_added", "added"), ("exact_removed", "removed"),
                                               ("lost", "lost"), ("rescued", "rescued"))):
        raise ValueError("Paired route and primary outcomes disagree")
    result["mirrors"] = mirrors(units, stats["registered"])
    return result
