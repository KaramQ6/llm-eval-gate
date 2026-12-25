"""Pure grading: one check against one output."""

import json

from .models import (
    Check,
    Contains,
    JsonFields,
    Judge,
    NotContains,
    Output,
    Rubric,
    ToolCalled,
)


class MissingJudge(RuntimeError):
    """A rubric check was requested but no judge is configured."""


def grade(check: Check, prompt: str, output: Output, judge: Judge | None) -> str | None:
    """Return None on success, otherwise the reason for the failure."""
    match check:
        case Contains(values=values):
            missing = [v for v in values if v.casefold() not in output.text.casefold()]
            return f"missing text: {missing}" if missing else None
        case NotContains(values=values):
            found = [v for v in values if v.casefold() in output.text.casefold()]
            return f"forbidden text: {found}" if found else None
        case ToolCalled(names=names):
            return None if output.tools == names else f"tools {output.tools}, expected {names}"
        case JsonFields(fields=fields):
            return _grade_json(output.text, fields)
        case Rubric(criteria=criteria):
            if judge is None:
                raise MissingJudge(criteria)
            return None if judge(criteria, prompt, output.text) else f"judge: {criteria}"


def _grade_json(text: str, fields: dict[str, object]) -> str | None:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        return f"invalid JSON: {error.msg}"
    if not isinstance(data, dict):
        return "JSON is not an object"
    wrong = {k: data.get(k) for k, v in fields.items() if k not in data or data[k] != v}
    return f"wrong fields: {wrong}" if wrong else None
