from quality_agent import Plan
from plan_normalizer import normalize_plan


def make_check(kind="not_null", threshold=1.0):
    return {
        "table_name": "customers",
        "column_name": "customer_id",
        "check_type": kind,
        "threshold": threshold
    }


def test_duplicate_removal():
    plan = Plan.model_validate({
        "checks": [make_check(), make_check()]
    })
    assert len(normalize_plan(plan).checks) == 1


def test_distinct_checks():
    plan = Plan.model_validate({
        "checks": [
            make_check("unique"),
            make_check("not_null")
        ]
    })
    assert len(normalize_plan(plan).checks) == 2


def test_threshold_preservation():
    plan = Plan.model_validate({
        "checks": [
            make_check(threshold=0.8),
            make_check(threshold=1.0)
        ]
    })
    assert len(normalize_plan(plan).checks) == 2


def test_idempotency():
    plan = Plan.model_validate({
        "checks": [make_check(), make_check()]
    })
    normalized = normalize_plan(plan)
    assert normalize_plan(normalized) == normalized


def test_original_plan_unchanged():
    plan = Plan.model_validate({
        "checks": [make_check(), make_check()]
    })
    normalize_plan(plan)
    assert len(plan.checks) == 2
