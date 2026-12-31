"""Count submitted identifiers directly from the verified archive, independent of the scorer."""
from functools import partial

from research import check_calibration74 as second
from research.check_calibration74 import CELLS, check


def crosscheck(panels, summary):
    variants = ("early_shuffled", "late_shuffled", "early_fixed", "late_fixed")
    contrasts = {
        "joint": ("late_fixed", "early_shuffled"),
        "timing_fixed": ("late_fixed", "early_fixed"),
        "timing_shuffled": ("late_shuffled", "early_shuffled"),
        "continuity_early": ("early_fixed", "early_shuffled"),
        "continuity_late": ("late_fixed", "late_shuffled"),
    }
    count = partial(second.signals, fee_a=100, prices=((100, 112), (100, 88)), split=True)
    return second.crosscheck(panels, summary, study="continuity-v76",
                             variants=variants, contrasts=contrasts, count=count)
