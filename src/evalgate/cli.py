"""Command line. Exit codes: 0 pass, 1 regression, 2 bad input or judge failure."""

import argparse
import importlib
import json
import os
import sys
from pathlib import Path

import httpx
from pydantic import ValidationError

from .calibration import calibrate
from .checks import MissingJudge
from .gate import Policy, violations
from .judge import HttpJudge, JudgeError
from .models import Case, Judge, Report, Target
from .report import markdown
from .runner import run


def load_cases(path: Path) -> list[Case]:
    lines = path.read_text(encoding="utf-8").splitlines()
    cases = [Case.model_validate_json(line) for line in lines if line.strip()]
    if len({c.id for c in cases}) != len(cases):
        raise ValueError(f"duplicate case id in {path}")
    return cases


def load_target(spec: str) -> Target:
    module, _, name = spec.partition(":")
    if not name:
        raise ValueError("target must look like package.module:function")
    sys.path.insert(0, os.getcwd())
    target: Target = getattr(importlib.import_module(module), name)
    return target


def judge_from_env() -> Judge | None:
    url, model = os.environ.get("JUDGE_BASE_URL"), os.environ.get("JUDGE_MODEL")
    if not url or not model:
        return None
    headers = {"Authorization": f"Bearer {os.environ.get('JUDGE_API_KEY', 'none')}"}
    return HttpJudge(httpx.Client(base_url=url, headers=headers, timeout=60), model)


def _run(args: argparse.Namespace) -> int:
    report = run(load_cases(args.cases), load_target(args.target), judge_from_env(), args.runs)
    baseline = None
    if args.baseline.exists():
        baseline = Report.model_validate_json(args.baseline.read_text(encoding="utf-8"))
    elif not args.update_baseline:
        print(f"no baseline at {args.baseline}: only the minimum pass rate applies")
    problems = violations(
        report, None if args.update_baseline else baseline, Policy(min_pass_rate=args.min_pass_rate)
    )
    text = markdown(report, problems)
    print(text)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as file:
            file.write(text)
    if args.update_baseline and not problems:
        args.baseline.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return 1 if problems else 0


def _calibrate(args: argparse.Namespace) -> int:
    judge = judge_from_env()
    if judge is None:
        raise ValueError("set JUDGE_BASE_URL and JUDGE_MODEL")
    rows = [json.loads(x) for x in args.labels.read_text(encoding="utf-8").splitlines() if x]
    verdicts = [judge(r["criteria"], r["input"], r["output"]) for r in rows]
    result = calibrate([r["human_pass"] for r in rows], verdicts)
    print(result.model_dump_json(indent=2))
    return 0 if result.kappa >= args.min_kappa else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evalgate")
    commands = parser.add_subparsers(required=True)
    r = commands.add_parser("run", help="run the cases and compare with the baseline")
    r.add_argument("cases", type=Path)
    r.add_argument("--target", required=True, help="package.module:function")
    r.add_argument("--baseline", type=Path, default=Path("baseline.json"))
    r.add_argument("--runs", type=int, default=5)
    r.add_argument("--min-pass-rate", type=float, default=0.8)
    r.add_argument("--update-baseline", action="store_true")
    r.set_defaults(handler=_run)
    c = commands.add_parser("calibrate", help="compare the judge with human labels")
    c.add_argument("labels", type=Path)
    c.add_argument("--min-kappa", type=float, default=0.6)
    c.set_defaults(handler=_calibrate)
    args = parser.parse_args(argv)
    try:
        code: int = args.handler(args)
        return code
    except (ValueError, KeyError, OSError, ValidationError, MissingJudge, JudgeError) as error:
        print(f"error: {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    except (ImportError, AttributeError) as error:
        print(f"error: cannot load target: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
