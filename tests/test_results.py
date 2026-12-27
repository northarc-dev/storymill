import json

import pytest
from pydantic import ValidationError

from storymill.results import FixResult, ImplementResult, ReviewResult


def parse(result_type, data):
    return result_type.model_validate_json(json.dumps(data))


def finding(**changes):
    return {"severity": "nit", "file": "a.py", "line": 3, "body": "Bug.", **changes}


def status(**changes):
    return {"id": "T1", "status": "fixed", "reason": "Gone.", **changes}


def test_review_without_earlier_statuses_is_valid():
    result = parse(ReviewResult, {"findings": [finding()]})
    assert result.earlier == [] and result.findings[0].line == 3


@pytest.mark.parametrize(
    "data",
    [
        [],
        {},
        {"findings": "none"},
        {"findings": ["bug"]},
        {"findings": [finding(severity="major")]},
        {"findings": [finding(file="")]},
        {"findings": [finding(line=0)]},
        {"findings": [finding(line="3")]},
        {"findings": [finding(line=True)]},
        {"findings": [finding(body="  ")]},
        {"findings": [], "earlier": [status(status="done")]},
        {"findings": [], "earlier": [status(reason=" ")]},
        {"findings": [], "earlier": [status(id=None)]},
    ],
)
def test_rejects_malformed_review(data):
    with pytest.raises(ValidationError):
        parse(ReviewResult, data)


@pytest.mark.parametrize("result_type", [ImplementResult, FixResult])
@pytest.mark.parametrize("data", [{}, {"summary": " "}, {"summary": 1}])
def test_writer_roles_need_a_summary(result_type, data):
    with pytest.raises(ValidationError):
        parse(result_type, data)


def test_errors_do_not_echo_agent_text():
    with pytest.raises(ValidationError) as e:
        parse(ReviewResult, {"findings": [finding(line="s3cret")]})
    assert "s3cret" not in str(e.value)


def test_errors_on_broken_json_do_not_echo_agent_text():
    with pytest.raises(ValidationError) as e:
        FixResult.model_validate_json("s3cret {")
    assert "s3cret" not in str(e.value)
