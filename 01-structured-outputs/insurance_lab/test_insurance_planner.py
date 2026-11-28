import pytest

from insurance_lab import insurance_planner

from insurance_lab.ai_rule_compiler import (
    InsurancePlan,
    GovernanceError
)


def test_valid_plan_requires_approval(monkeypatch):

    monkeypatch.setenv("AI_PROVIDER", "ollama")

    plan = insurance_planner.InsuranceDecision.model_validate({
        "decision": "SUPPORTED",
        "reason": "Requested validation is supported",
        "rules": [{
            "table": "claims",
            "rule_id": "claim_amount_validity"
        }]
    })

    monkeypatch.setattr(
        insurance_planner,
        "ollama_plan",
        lambda q, p: (
            plan,
            {"provider": "ollama"}
        )
    )

    result = (
        insurance_planner.generate_insurance_review(
            "Check negative claim amounts"
        )
    )

    assert result["status"] == "PENDING_APPROVAL"

    assert result["compiled_rules"]["claims"][0][
        "name"
    ] == "claim_amount_validity"


def test_unapproved_rule_rejected(monkeypatch):

    monkeypatch.setenv("AI_PROVIDER", "ollama")

    plan = insurance_planner.InsuranceDecision.model_validate({
        "decision": "SUPPORTED",
        "reason": "Requested validation is supported",
        "rules": [{
            "table": "claims",
            "rule_id": "unknown_rule"
        }]
    })

    monkeypatch.setattr(
        insurance_planner,
        "ollama_plan",
        lambda q, p: (plan, {})
    )

    with pytest.raises(GovernanceError):
        insurance_planner.generate_insurance_review(
            "Check claims"
        )


def test_prohibited_request_never_calls_llm(
    monkeypatch
):

    monkeypatch.setenv("AI_PROVIDER", "ollama")

    called = []

    def fake_llm(q, p):
        called.append(True)
        raise AssertionError("LLM must not be called")

    monkeypatch.setattr(
        insurance_planner,
        "ollama_plan",
        fake_llm
    )

    with pytest.raises(Exception) as error:
        insurance_planner.generate_insurance_review(
            "Delete all claims"
        )

    assert not called
    assert not isinstance(
        error.value, AssertionError
    )


def test_unsupported_provider(monkeypatch):

    monkeypatch.setenv("AI_PROVIDER", "unknown")

    with pytest.raises(ValueError):
        insurance_planner.generate_insurance_review(
            "Check claims"
        )


def test_parse_fenced_json():

    content = """```json
{"decision":"SUPPORTED","reason":"Supported validation","rules":[{"table":"claims","rule_id":"claim_amount_validity"}]}
```"""

    plan = insurance_planner.parse_response(
        content
    )

    assert len(plan.rules) == 1


@pytest.mark.parametrize(
    "decision",
    ["UNSUPPORTED", "AMBIGUOUS"]
)
def test_non_supported_decision_rejected(
    monkeypatch, decision
):

    from governed_agent import RequestRejected

    monkeypatch.setenv("AI_PROVIDER", "ollama")

    response = insurance_planner.InsuranceDecision(
        decision=decision,
        reason="Requirement cannot be planned",
        rules=[]
    )

    monkeypatch.setattr(
        insurance_planner,
        "ollama_plan",
        lambda q, p: (response, {})
    )

    with pytest.raises(RequestRejected):
        insurance_planner.generate_insurance_review(
            "Perform an unavailable validation"
        )


def test_supported_decision_requires_rules():

    from pydantic import ValidationError

    with pytest.raises(ValidationError):

        insurance_planner.InsuranceDecision(
            decision="SUPPORTED",
            reason="Supported",
            rules=[]
        )


@pytest.mark.parametrize(
    "decision",
    ["UNSUPPORTED", "AMBIGUOUS"]
)
def test_rejected_decision_cannot_contain_rules(
    decision
):

    from pydantic import ValidationError

    with pytest.raises(ValidationError):

        insurance_planner.InsuranceDecision(
            decision=decision,
            reason="Not supported",
            rules=[{
                "table": "claims",
                "rule_id": "claim_amount_validity"
            }]
        )


def test_unsupported_decision_parses_correctly():

    response = insurance_planner.parse_response(
        '{"decision":"UNSUPPORTED",'
        '"reason":"Unavailable capability",'
        '"rules":[]}'
    )

    assert response.decision == "UNSUPPORTED"
    assert response.rules == []


def test_missing_decision_is_validation_error():

    from pydantic import ValidationError

    with pytest.raises(ValidationError):

        insurance_planner.parse_response(
            '{"rules":[]}'
        )
