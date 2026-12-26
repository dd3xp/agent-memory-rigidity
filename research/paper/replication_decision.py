"""Offline decision aid. Never launches jobs, changes admissions, or refills a stopped study."""

from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product

from .acquisition_roles import DATA, encode, read, require, rows
from .choice_resolution import TARGET, OPPORTUNITIES, chance, equal_net, first_balanced
from .opposed_sources import registration, release
from .release_inventory import EARLY, PROTOCOLS

OUT = DATA.parent / "replication-decision"
WRITERS, ACQUIRE, READER, CAP = 6, 3, 32, 220
SCENARIOS = ("independent_pairs", "shared_sign")


def audit_plan(plan, protocol):
    """Read only the design counts and confirm that each arm has every planned cell."""
    cap = protocol["budget"]
    require(len(plan["schedule"]) == WRITERS and
            plan["attempt_cap"] == cap["maximum_physical_sends"] == CAP and
            cap["maximum_acquisition"] == WRITERS*ACQUIRE and
            cap["maximum_evaluation"] == WRITERS*READER and
            cap["maximum_logical"] == WRITERS*(ACQUIRE+READER), "Changed ceilings")
    dimensions = ("ledger", "changed", "width", "arm")
    want = Counter(product(("flat", "growing"), (False, True), range(1, 5), ("note", "off")))
    for group in plan["schedule"]:
        seq = group["sequence"]
        require(len(group["acquisition"]) == ACQUIRE and len(seq) == READER and
                Counter(tuple(x[k] for k in dimensions) for x in seq) == want, "Changed factorial")
        exposed = [x for x in seq if x["changed"] and x["ledger"] == "growing"
                   and x["width"] >= 2 and x["arm"] == "note"]
        require(len(exposed) == OPPORTUNITIES, "Primary opportunity mismatch")


def verify_sources():
    base, attempt, exchange = [read(registration(v)) for v in (44, 45, 46)]
    require(attempt["prior_protocol_sha256"] == sha256(registration(44).read_bytes()).hexdigest()
            and all(base[k] == attempt[k] for k in ("primary", "test"))
            and exchange["primary"] != attempt["primary"], "Different replication target")
    # Exact text matching only. Other related designs need separate substantive review.
    earlier = {PROTOCOLS / p for p in EARLY.values()}
    originals = earlier | {registration(v) for v in range(6, 47)}
    require({p for p in originals if read(p).get("primary") == base["primary"]}
            == {registration(44), registration(45)}, "Check for another matching protocol")
    for v, protocol in ((44, base), (45, attempt)):
        src = release(v) / "plan.json"
        require(sha256(src.read_bytes()).hexdigest() == protocol["plan_sha256"], "Plan bytes")
        audit_plan(read(src), protocol)
    stopped, = (r for r in rows(DATA / "roles.csv") if r["version"] == "45")
    require(int(stopped["eligible"]) == WRITERS and int(stopped["author_calls"]) == WRITERS*ACQUIRE
            and int(stopped["reader_calls"]) == 175 and int(stopped["failures"]) == 27
            and int(stopped["author_calls"]) + int(stopped["reader_calls"]) +
            int(stopped["failures"]) == CAP, "Recheck physical spend")


def capacity(admitted, extra):
    """A necessary send-count condition only. Waiting and fatal errors are not modeled."""
    require(type(admitted) is int and 0 <= admitted <= WRITERS and type(extra) is int and
            extra >= 0, "Invalid count")
    calls = WRITERS*ACQUIRE + admitted*READER
    return dict(admitted=admitted, primary_pairs=OPPORTUNITIES*admitted, logical=calls,
                extra_sends=extra, margin=CAP-calls-extra, fits=int(calls+extra <= CAP))


def tables():
    verify_sources()
    costs = [capacity(h, x) for h in range(WRITERS+1) for x in (0, 10, 11, 27)]
    alternatives, fixed = [], []
    for net, reverse, mode in product(range(4), (0, 1), SCENARIOS):
        h = first_balanced(net, reverse, mode)
        freq = chance(WRITERS, net, reverse, mode)
        alternatives.append(dict(net=Fraction(net, 6), opposite=Fraction(reverse, 6), mode=mode,
                                 probability=freq, percent=f"{float(100*freq):.3f}",
                                 at_least_80=int(freq >= TARGET), first_even_through_24=h or "",
                                 hypothetical_full_calls=(READER+ACQUIRE)*h if h else ""))
    for h in range(1, WRITERS+1):
        one, two = equal_net(h)
        fixed.append(dict(admitted=h, pairs=OPPORTUNITIES*h, one_plus_two_ties=int(one),
                          two_plus_one_minus=int(two),
                          **{f"{m}_opposite_{r}_sixths": chance(h, 2, r, m)
                             for r, m in product((0, 1), SCENARIOS)}))
    return {"capacity.csv": costs, "alternatives.csv": alternatives, "enrollment.csv": fixed}


def check():
    data = tables()
    for name, records in data.items():
        require(encode(records) == (OUT / name).read_bytes(), "Table changed: " + name)
    material = [r for r in data["alternatives.csv"] if r["net"] == Fraction(1, 3)]
    require(len(material) == 4, "Missing planning scenarios")
    count = sum(r["at_least_80"] for r in material)
    margin = capacity(WRITERS, 27)["margin"]
    print("At least 80% at six histories:", count, "of 4")
    print("Margin with 27 extra sends:", margin)
    if count < len(material) or margin < 0:
        print("Do not repeat unchanged. No new run requested.")
    print("Only the prespecified choice endpoint is tested. Charges require joint delivery.")


if __name__ == "__main__":
    check()
