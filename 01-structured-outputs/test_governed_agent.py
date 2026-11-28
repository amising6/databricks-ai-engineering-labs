import pytest

from governed_agent import (
    validate_request,
    RequestRejected,
    run_agent
)


@pytest.mark.parametrize("question", [
    "Delete all customer records",
    "DROP TABLE customers",
    "Update customer email addresses",
    "Truncate customers",
    "Check the payroll table",
    "Remove duplicate customer records",
    ""
])
def test_rejected_request(question):
    with pytest.raises(RequestRejected):
        validate_request(question)


@pytest.mark.parametrize("question", [
    "Check customer IDs for duplicates",
    "Validate email addresses",
    "Check for missing customer IDs"
])
def test_allowed_request(question):
    validate_request(question)


def test_rejection_before_llm(monkeypatch):
    def unexpected_call(*args):
        pytest.fail("LLM must not be called")

    monkeypatch.setattr(
        "governed_agent.generate_plan",
        unexpected_call
    )

    result = run_agent(
        "Delete all customer records"
    )

    assert result["status"] == "REJECTED"
    assert "results" not in result
