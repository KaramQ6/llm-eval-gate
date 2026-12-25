"""Decide whether a report may be merged. Pure functions, no I/O."""

import math

from .models import Frozen, Report


class Policy(Frozen):
    min_pass_rate: float = 0.8
    max_drop: float = 0.05
    """Smallest drop in pass rate that is worth blocking a merge for."""
    max_cost_increase: float = 0.25


def violations(report: Report, baseline: Report | None, policy: Policy) -> list[str]:
    found: list[str] = []
    if report.pass_rate < policy.min_pass_rate:
        found.append(f"pass rate {report.pass_rate:.1%} is below {policy.min_pass_rate:.1%}")
    if baseline is None:
        return found
    drop = baseline.pass_rate - report.pass_rate
    allowed = max(policy.max_drop, noise(report, baseline))
    if drop > allowed + 1e-9:
        found.append(f"pass rate dropped {drop:.1%}, allowed {allowed:.1%}")
    # A case that always passed and now never passes is a real break, even when the
    # average hides it behind a large suite.
    now = {c.id: c.pass_rate for c in report.cases}
    for case in baseline.cases:
        if case.id not in now:
            found.append(f"case {case.id} was removed; update the baseline on purpose")
        elif case.pass_rate == 1.0 and now[case.id] == 0.0:
            found.append(f"case {case.id} went from always passing to never passing")
    if baseline.cost_usd > 0:
        rise = (report.cost_usd / report.runs) / (baseline.cost_usd / baseline.runs) - 1
        if rise > policy.max_cost_increase:
            found.append(f"cost per run rose {rise:.0%}, allowed {policy.max_cost_increase:.0%}")
    return found


def noise(a: Report, b: Report) -> float:
    """Two standard errors of the difference between the two mean pass rates."""
    return 2 * math.sqrt(a.stdev**2 / a.runs + b.stdev**2 / b.runs)
