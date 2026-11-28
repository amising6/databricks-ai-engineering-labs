from quality_agent import Plan


def normalize_plan(plan: Plan) -> Plan:
    seen = set()
    checks = []

    for check in plan.checks:
        key = (
            check.table_name,
            check.column_name,
            check.check_type,
            check.threshold
        )

        if key not in seen:
            seen.add(key)
            checks.append(check)

    return Plan(checks=checks)
