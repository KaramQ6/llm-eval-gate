"""Render a report as Markdown for a CI job summary."""

from collections.abc import Sequence

from .models import Report


def markdown(report: Report, problems: Sequence[str]) -> str:
    lines = [
        f"## Eval gate: {'FAILED' if problems else 'passed'}",
        "",
        f"- Pass rate: **{report.pass_rate:.1%}** (stdev {report.stdev:.1%}, {report.runs} runs)",
        f"- p95 latency: {report.p95_latency_ms:.1f} ms",
        f"- Cost: ${report.cost_usd:.4f}",
        *(f"- Blocked: {p}" for p in problems),
        "",
        "| Case | Pass rate | Failures |",
        "|---|---|---|",
    ]
    for case in report.cases:
        reasons = "; ".join(case.failures).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {case.id} | {case.pass_rate:.0%} | {reasons} |")
    return "\n".join(lines) + "\n"
