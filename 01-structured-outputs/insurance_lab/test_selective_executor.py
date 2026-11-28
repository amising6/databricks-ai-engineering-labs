import pytest

from insurance_lab.ai_rule_compiler import (
    InsurancePlan,
    GovernanceError,
    prepare_for_review,
    approve_plan
)

from insurance_lab.selective_executor import (
    execute_approved_plan
)


def make_review():

    plan = InsurancePlan.model_validate({
        "rules": [{
            "table": "claims",
            "rule_id": "claim_amount_validity"
        }]
    })

    return prepare_for_review(plan)


def test_execution_without_approval():

    review = make_review()

    with pytest.raises(GovernanceError):
        execute_approved_plan(
            review, None, None
        )


def test_modified_approval_rejected():

    review = make_review()

    approval = approve_plan(
        review,
        review["fingerprint"]
    )

    approval["compiled_rules"]["claims"][0][
        "check"
    ]["arguments"]["limit"] = 100

    with pytest.raises(GovernanceError):
        execute_approved_plan(
            approval, None, None
        )
