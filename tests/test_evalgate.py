import itertools
import json
from pathlib import Path

import httpx
import pytest

from evalgate.calibration import calibrate
from evalgate.checks import MissingJudge, grade
from evalgate.cli import load_cases, main
from evalgate.gate import Policy, violations
from evalgate.judge import HttpJudge, JudgeError
from evalgate.models import Case, CaseResult, Contains, JsonFields, Output, Report, Rubric
from evalgate.runner import run

EXAMPLES = Path(__file__).parent.parent / "examples"
CASES = str(EXAMPLES / "cases.jsonl")


def case(id: str = "a") -> Case:
    return Case(id=id, input="q", checks=(Contains(kind="contains", values=("yes",)),))


def report(rate: float, stdev: float = 0.0, cost: float = 1.0, **cases: float) -> Report:
    results = tuple(CaseResult(id=k, pass_rate=v, failures=()) for k, v in cases.items())
    return Report(
        runs=5, pass_rate=rate, stdev=stdev, p95_latency_ms=1, cost_usd=cost, cases=results
    )


def test_flaky_target_is_measured_not_hidden():
    answers = itertools.cycle(["yes", "no"])
    result = run([case()], lambda _: Output(text=next(answers)), runs=4)
    assert result.pass_rate == 0.5
    assert result.stdev > 0.5


def test_crash_counts_as_failure_and_other_cases_continue():
    def target(prompt: str) -> Output:
        if prompt == "boom":
            raise TimeoutError("slow")
        return Output(text="yes")

    bad = case("bad").model_copy(update={"input": "boom"})
    result = run([bad, case("good")], target, runs=2)
    assert [c.pass_rate for c in result.cases] == [0.0, 1.0]
    assert "TimeoutError" in result.cases[0].failures[0]


@pytest.mark.parametrize(
    ("text", "ok"),
    [('{"a": 1}', True), ('{"a": 2}', False), ("{}", False), ("[1]", False), ("nope", False)],
)
def test_json_check(text: str, ok: bool):
    check = JsonFields(kind="json_fields", fields={"a": 1})
    assert (grade(check, "", Output(text=text), None) is None) is ok


def test_json_field_expected_null_must_still_be_present():
    check = JsonFields(kind="json_fields", fields={"a": None})
    assert grade(check, "", Output(text="{}"), None) is not None


def test_rubric_without_judge_is_an_error_not_a_pass():
    with pytest.raises(MissingJudge):
        grade(Rubric(kind="rubric", criteria="polite"), "", Output(text="x"), None)


def test_gate_blocks_real_drop_but_tolerates_noise():
    policy = Policy()
    assert violations(report(0.85), report(0.95), policy)
    assert not violations(report(0.85, stdev=0.1), report(0.95, stdev=0.1), policy)


def test_gate_catches_broken_case_hidden_by_the_average():
    found = violations(report(0.97, a=0.0, b=1.0), report(0.98, a=1.0, b=1.0), Policy())
    assert found == ["case a went from always passing to never passing"]


def test_gate_flags_removed_cases_and_cost():
    found = violations(report(1, cost=2, b=1.0), report(1, cost=1, a=1.0, b=1.0), Policy())
    assert len(found) == 2


def test_calibration_matches_hand_computed_kappa():
    # 20 yes/yes, 5 yes/no, 10 no/yes, 15 no/no: the standard textbook table, kappa = 0.4
    human = [True] * 25 + [False] * 25
    judge = [True] * 20 + [False] * 5 + [True] * 10 + [False] * 15
    result = calibrate(human, judge)
    assert result.kappa == pytest.approx(0.4)
    assert (result.false_pass_rate, result.false_fail_rate) == (0.4, 0.2)


def http_judge(content: str, status: int = 200) -> HttpJudge:
    body = {"choices": [{"message": {"content": content}}]}
    transport = httpx.MockTransport(lambda _: httpx.Response(status, json=body))
    return HttpJudge(httpx.Client(base_url="http://judge/v1/", transport=transport), "m")


def test_http_judge_reads_verdict():
    assert http_judge('{"reason": "ok", "pass": true}')("c", "q", "a") is True


@pytest.mark.parametrize("content", ["not json", "{}", '{"pass": "false"}', "[]"])
def test_http_judge_refuses_unusable_verdicts(content: str):
    with pytest.raises(JudgeError):
        http_judge(content)("c", "q", "a")


def test_http_judge_wraps_server_errors():
    with pytest.raises(JudgeError):
        http_judge("{}", status=500)("c", "q", "a")


def test_cli_end_to_end(tmp_path: Path):
    baseline = str(tmp_path / "baseline.json")
    common = ["run", CASES, "--runs", "2", "--baseline", baseline]
    assert main([*common, "--target", "support_bot:answer", "--update-baseline"]) == 0
    assert main([*common, "--target", "support_bot:answer"]) == 0
    assert main([*common, "--target", "support_bot:answer_regressed"]) == 1


@pytest.mark.parametrize("target", ["support_bot", "nope:x", "support_bot:nope"])
def test_cli_bad_target_exits_2(target: str):
    assert main(["run", CASES, "--target", target]) == 2


def test_duplicate_ids_are_rejected(tmp_path: Path):
    path = tmp_path / "cases.jsonl"
    row = case().model_dump_json()
    path.write_text(f"{row}\n{row}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        load_cases(path)


def test_labels_file_is_well_formed():
    rows = [json.loads(x) for x in (EXAMPLES / "labels.jsonl").read_text("utf-8").splitlines()]
    assert {type(r["human_pass"]) for r in rows} == {bool}
