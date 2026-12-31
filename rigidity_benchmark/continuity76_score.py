"""Use the v74 gates verbatim. Fees are now 100 vs 112 and 100 vs 88."""
from . import continuity76_design as d
from .calibration74_score import choose, paired_development


def score(cell, report):
    return paired_development(d, cell, report, (100, 88), (
        ("joint", ("late", "fixed"), ("early", "shuffled")),
        ("timing_fixed", ("late", "fixed"), ("early", "fixed")),
        ("timing_shuffled", ("late", "shuffled"), ("early", "shuffled")),
        ("continuity_early", ("early", "fixed"), ("early", "shuffled")),
        ("continuity_late", ("late", "fixed"), ("late", "shuffled")),
    ))


def finalize(results):
    return choose(d, results, d.PRIORITY)
