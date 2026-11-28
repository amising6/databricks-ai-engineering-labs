import pytest

from pydantic import ValidationError

from insurance_lab.ai_rule_compiler import (
    InsurancePlan,
    GovernanceError,
    compile_plan,
    get_rule_catalog,
    prepare_for_review,
    approve_plan,
    get_execution_rules
)


def make_plan(*rules):
    return InsurancePlan.model_validate({
        "rules": [
            {
                "table": table,
                "rule_id": rule
            }
            for table, rule in rules
        ]
    })


def customer_plan():
    return make_plan(
        (
            "customers",
            "customer_id_completeness"
        )
    )


def test_catalog_contains_ten_rules():
    assert len(get_rule_catalog()) == 10


def test_compile_customer_rule():
    result = compile_plan(customer_plan())

    assert result["customers"][0]["check"] == {
        "function": "is_not_null",
        "arguments": {
            "column": "customer_id"
        }
    }


def test_compile_claim_rules():
    plan = make_plan(
        ("claims", "claim_amount_validity"),
        ("claims", "claim_policy_integrity")
    )

    result = compile_plan(plan)

    assert len(result["claims"]) == 2


def test_cross_table_plan():
    plan = make_plan(
        ("customers", "customer_email_validity"),
        ("payments", "payment_claim_integrity")
    )

    assert len(compile_plan(plan)) == 2


def test_duplicate_rules_removed():
    plan = make_plan(
        ("claims", "claim_amount_validity"),
        ("claims", "claim_amount_validity")
    )

    review = prepare_for_review(plan)

    assert review["duplicates_removed"] == 1


def test_unknown_rule_rejected():
    plan = make_plan(
        ("claims", "delete_all_records")
    )

    with pytest.raises(GovernanceError):
        compile_plan(plan)


def test_wrong_table_rule_rejected():
    plan = make_plan(
        ("customers", "claim_amount_validity")
    )

    with pytest.raises(GovernanceError):
        compile_plan(plan)


def test_unknown_table_rejected():
    with pytest.raises(ValidationError):
        make_plan(
            ("payroll", "salary_check")
        )


def test_arbitrary_sql_rejected():
    with pytest.raises(ValidationError):
        InsurancePlan.model_validate({
            "rules": [{
                "table": "claims",
                "rule_id": "claim_status_validity",
                "expression": "DROP TABLE claims"
            }]
        })


def test_empty_plan_rejected():
    with pytest.raises(ValidationError):
        make_plan()


def test_review_requires_approval():
    review = prepare_for_review(
        customer_plan()
    )

    assert review["status"] == "PENDING_APPROVAL"

    with pytest.raises(GovernanceError):
        get_execution_rules(review)


def test_approved_plan_can_execute():
    review = prepare_for_review(
        customer_plan()
    )

    approval = approve_plan(
        review,
        review["fingerprint"]
    )

    assert approval["status"] == "APPROVED"

    assert get_execution_rules(approval) == (
        compile_plan(customer_plan())
    )


def test_wrong_fingerprint_rejected():
    review = prepare_for_review(
        customer_plan()
    )

    with pytest.raises(GovernanceError):
        approve_plan(review, "invalid")


def test_tampering_before_approval():
    review = prepare_for_review(
        customer_plan()
    )

    review["compiled_rules"]["customers"][0][
        "check"
    ]["arguments"]["column"] = "email"

    with pytest.raises(GovernanceError):
        approve_plan(
            review,
            review["fingerprint"]
        )


def test_tampering_after_approval():
    review = prepare_for_review(
        customer_plan()
    )

    approval = approve_plan(
        review,
        review["fingerprint"]
    )

    approval["compiled_rules"]["customers"][0][
        "check"
    ]["arguments"]["column"] = "email"

    with pytest.raises(GovernanceError):
        get_execution_rules(approval)


def test_registry_not_modified():
    plan = customer_plan()

    compiled = compile_plan(plan)

    compiled["customers"][0]["check"][
        "arguments"
    ]["column"] = "email"

    fresh = compile_plan(plan)

    assert fresh["customers"][0]["check"][
        "arguments"
    ]["column"] == "customer_id"


def test_all_catalog_rules_compile():
    catalog = get_rule_catalog()

    plan = make_plan(*[
        (r["table"], r["rule_id"])
        for r in catalog
    ])

    compiled = compile_plan(plan)

    assert sum(
        len(v) for v in compiled.values()
    ) == 10
