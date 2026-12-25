"""Run every case several times, because one run of a sampled model proves little."""

import math
import statistics
import time
from collections.abc import Sequence

from .checks import grade
from .models import Case, CaseResult, Judge, Report, Target


def run(cases: Sequence[Case], target: Target, judge: Judge | None = None, runs: int = 5) -> Report:
    if runs < 1:
        raise ValueError("runs must be at least 1")
    if not cases:
        raise ValueError("no cases to run")
    passes = [0] * runs  # passed cases per run: the spread between runs is the noise
    latencies: list[float] = []
    cost = 0.0
    results: list[CaseResult] = []
    for case in cases:
        failures: list[str] = []
        passed = 0
        for run_index in range(runs):
            started = time.perf_counter()
            try:
                output = target(case.input)
            except Exception as error:  # noqa: BLE001 - a crash is a failed case
                failures.append(f"crashed: {type(error).__name__}: {error}")
                continue
            finally:
                latencies.append((time.perf_counter() - started) * 1000)
            cost += output.cost_usd
            reasons = [r for c in case.checks if (r := grade(c, case.input, output, judge))]
            failures.extend(reasons)
            if not reasons:
                passed += 1
                passes[run_index] += 1
        results.append(
            CaseResult(id=case.id, pass_rate=passed / runs, failures=tuple(dict.fromkeys(failures)))
        )
    rates = [p / len(cases) for p in passes]
    return Report(
        runs=runs,
        pass_rate=statistics.fmean(rates),
        stdev=statistics.stdev(rates) if runs > 1 else 0.0,
        p95_latency_ms=sorted(latencies)[math.ceil(0.95 * len(latencies)) - 1],
        cost_usd=cost,
        cases=tuple(results),
    )
