from insurance_lab.ai_rule_compiler import (
    InsurancePlan,
    get_rule_catalog,
    prepare_for_review
)

SCENARIOS = {
    "Customer data quality": [
        ("customers", "customer_id_completeness"),
        ("customers", "customer_email_validity")
    ],
    "Policy data quality": [
        ("policies", "policy_id_uniqueness"),
        ("policies", "policy_date_validity"),
        ("policies", "policy_customer_integrity")
    ],
    "Claims amount and policy integrity": [
        ("claims", "claim_amount_validity"),
        ("claims", "claim_policy_integrity")
    ],
    "Complete claims validation": [
        ("claims", "claim_amount_validity"),
        ("claims", "claim_status_validity"),
        ("claims", "claim_policy_integrity")
    ],
    "Payment data quality": [
        ("payments", "payment_amount_validity"),
        ("payments", "payment_claim_integrity")
    ],
    "Full insurance quality assessment": [
        (rule["table"], rule["rule_id"])
        for rule in get_rule_catalog()
    ]
}


def generate_demo_review(scenario):

    if scenario not in SCENARIOS:
        raise ValueError("Unknown demo scenario")

    plan = InsurancePlan.model_validate({
        "rules": [
            {
                "table": table,
                "rule_id": rule
            }
            for table, rule in SCENARIOS[scenario]
        ]
    })

    review = prepare_for_review(plan)

    review["request"] = scenario

    review["telemetry"] = {
        "provider": "demo",
        "model": None,
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "duration_seconds": 0,
        "live_ai": False
    }

    return review
