import json

from insurance_lab.audit import (
    new_workflow_id,
    create_event,
    create_run_record,
    export_audit
)

from insurance_lab.demo_provider import (
    generate_demo_review
)

from insurance_lab.ai_rule_compiler import (
    approve_plan
)

from insurance_lab.lightweight_engine import (
    execute_lightweight
)


def test_workflow_ids_are_unique():

    assert new_workflow_id() != new_workflow_id()


def test_audit_event_structure():

    workflow_id = new_workflow_id()

    event = create_event(
        workflow_id,
        "PLAN_APPROVED",
        "SUCCESS"
    )

    assert event["workflow_id"] == workflow_id
    assert event["timestamp_utc"]
    assert event["event_id"]


def test_audit_export():

    event = create_event(
        new_workflow_id(),
        "PLAN_GENERATED",
        "SUCCESS"
    )

    result = json.loads(
        export_audit([event], [])
    )

    assert len(result["audit_events"]) == 1
    assert result["execution_history"] == []


def test_completed_run_record():

    review = generate_demo_review(
        "Customer data quality"
    )

    approval = approve_plan(
        review,
        review["fingerprint"]
    )

    result = execute_lightweight(approval)

    record = create_run_record(
        new_workflow_id(),
        review,
        approval,
        result
    )

    assert record["records_processed"] == 10000
    assert record["quarantined_records"] == 200
    assert record["provider"] == "demo"
    assert record["total_tokens"] == 0
    assert record["approval_fingerprint"] == (
        approval["fingerprint"]
    )
