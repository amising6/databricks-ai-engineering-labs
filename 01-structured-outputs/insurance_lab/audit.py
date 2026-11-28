import json

from datetime import datetime, timezone
from uuid import uuid4


def utc_now():

    return datetime.now(
        timezone.utc
    ).isoformat()


def new_workflow_id():

    return str(uuid4())


def create_event(
    workflow_id,
    action,
    status,
    **details
):

    return {
        "event_id": str(uuid4()),
        "workflow_id": workflow_id,
        "timestamp_utc": utc_now(),
        "action": action,
        "status": status,
        "details": details
    }


def create_run_record(
    workflow_id,
    review,
    approval,
    result
):

    telemetry = review.get("telemetry", {})

    return {
        "run_id": str(uuid4()),
        "workflow_id": workflow_id,
        "completed_at_utc": utc_now(),
        "request": review.get("request"),
        "provider": telemetry.get("provider"),
        "model": telemetry.get("model"),
        "total_tokens": telemetry.get("total_tokens"),
        "planning_seconds": telemetry.get(
            "duration_seconds"
        ),
        "execution_engine": result.get(
            "execution_engine"
        ),
        "approval_fingerprint": approval["fingerprint"],
        "selected_rules": approval["plan"]["rules"],
        "records_processed": result["total_records"],
        "valid_records": result["valid_records"],
        "quarantined_records": result[
            "quarantined_records"
        ],
        "rule_violations": result[
            "total_rule_violations"
        ],
        "execution_seconds": result[
            "execution_seconds"
        ],
        "status": result["status"]
    }


def export_audit(events, runs):

    return json.dumps({
        "audit_events": events,
        "execution_history": runs
    }, indent=2, default=str)
