# llm-eval-gate

A pull request that makes an LLM feature worse should fail CI, like one that breaks a unit test.
This tool runs a set of cases several times, compares the result with a saved baseline and exits
with 1 when quality really dropped.

```bash
pip install .
cd examples
evalgate run cases.jsonl --target support_bot:answer            # exit 0
evalgate run cases.jsonl --target support_bot:answer_regressed  # exit 1
```

```
## Eval gate: FAILED
- Pass rate: 50.0% (stdev 0.0%, 5 runs)
- Blocked: pass rate dropped 50.0%, allowed 5.0%
- Blocked: case order-lookup went from always passing to never passing
```

The example target is a small rule-based bot, so this works with no API key.

## Three ideas behind it

**One run proves little.** The same prompt can pass now and fail a minute later. Every case runs
N times, and a drop only blocks the merge when it is larger than both 5 points and two standard
errors of the difference.

**An average hides broken cases.** One case that goes from always passing to never passing blocks
the merge, even when the total barely moves.

**A judge needs a test too.** `evalgate calibrate` runs the LLM judge on answers that people
already labelled, and reports Cohen's kappa, the false pass rate and the false fail rate. It
exits with 1 when kappa is under 0.6.

```bash
export JUDGE_BASE_URL=http://localhost:11434/v1/ JUDGE_MODEL=your-model
evalgate calibrate examples/labels.jsonl
```

## Checks

| Kind | Passes when |
|---|---|
| `contains`, `not_contains` | the text is, or is not, in the answer |
| `json_fields` | the answer is a JSON object with these values |
| `tool_called` | exactly these tools were called, in this order |
| `rubric` | the LLM judge accepts the answer |

A rubric with no judge configured is an error with exit code 2. It is never counted as a pass.

## Use your own system

A target is one function that takes the input and returns an `Output`:

```python
from evalgate.models import Output

def answer(message: str) -> Output:
    reply = my_agent(message)
    return Output(text=reply.text, tools=reply.tool_names, cost_usd=reply.cost)
```

After a change that is worse on purpose, or a new case, save a new baseline with
`--update-baseline` and commit it, so the reviewer sees the new numbers.

## Limits

- Cases run one after another. Add threads when a suite gets slow.
- The two standard errors rule is a simple approximation and is weak with few runs. Use at least 5.
- `examples/labels.jsonl` has 6 rows to show the format. A calibration you can trust needs
  50 or more.
