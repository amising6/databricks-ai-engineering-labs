def rule(name, function, **arguments):
    return {
        "name": name,
        "criticality": "error",
        "check": {
            "function": function,
            "arguments": arguments
        }
    }


RULES = {
    "customers": [
        rule(
            "customer_id_completeness",
            "is_not_null",
            column="customer_id"
        ),
        rule(
            "customer_email_validity",
            "is_valid_email",
            column="email"
        )
    ],

    "policies": [
        rule(
            "policy_id_uniqueness",
            "is_unique",
            columns=["policy_id"]
        ),
        rule(
            "policy_date_validity",
            "sql_expression",
            expression="effective_date < expiration_date"
        ),
        rule(
            "policy_customer_integrity",
            "foreign_key",
            columns=["customer_id"],
            ref_columns=["customer_id"],
            ref_df_name="customers"
        )
    ],

    "claims": [
        rule(
            "claim_amount_validity",
            "is_not_less_than",
            column="claim_amount",
            limit=0
        ),
        rule(
            "claim_status_validity",
            "sql_expression",
            expression="claim_status IN ('OPEN', 'CLOSED', 'PENDING')",
            columns=["claim_status"]
        ),
        rule(
            "claim_policy_integrity",
            "foreign_key",
            columns=["policy_id"],
            ref_columns=["policy_id"],
            ref_df_name="policies"
        )
    ],

    "payments": [
        rule(
            "payment_amount_validity",
            "is_not_less_than",
            column="payment_amount",
            limit=0
        ),
        rule(
            "payment_claim_integrity",
            "foreign_key",
            columns=["claim_id"],
            ref_columns=["claim_id"],
            ref_df_name="claims"
        )
    ]
}
