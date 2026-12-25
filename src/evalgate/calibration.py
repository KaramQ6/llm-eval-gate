"""Compare judge verdicts with human labels before trusting the judge."""

from collections import Counter
from collections.abc import Sequence

from .models import Frozen


class Calibration(Frozen):
    n: int
    agreement: float
    kappa: float
    """Cohen's kappa: agreement beyond what chance alone would give."""
    false_pass_rate: float
    """Share of human-rejected outputs that the judge accepted."""
    false_fail_rate: float
    """Share of human-accepted outputs that the judge rejected."""


def calibrate(human: Sequence[bool], judge: Sequence[bool]) -> Calibration:
    if len(human) != len(judge) or not human:
        raise ValueError("need the same, non-zero number of human and judge verdicts")
    n = len(human)
    cell = Counter(zip(human, judge, strict=True))
    good, bad = sum(human), n - sum(human)
    agreement = (cell[True, True] + cell[False, False]) / n
    judged_good = sum(judge)
    chance = (good * judged_good + bad * (n - judged_good)) / n**2
    return Calibration(
        n=n,
        agreement=agreement,
        kappa=1.0 if chance == 1 else (agreement - chance) / (1 - chance),
        false_pass_rate=cell[False, True] / bad if bad else 0.0,
        false_fail_rate=cell[True, False] / good if good else 0.0,
    )
