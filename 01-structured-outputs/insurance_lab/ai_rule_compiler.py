import hashlib
import json

from copy import deepcopy
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from insurance_lab.rule_registry import RULES


class RuleSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table: Literal[
        "customers",
        "policies",
        "claims",
        "payments"
    ]

    rule_id: str = Field(
        min_length=1,
        max_length=100
    )


class InsurancePlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rules: list[RuleSelection] = Field(
        min_length=1,
        max_length=20
    )


class GovernanceError(Exception):
    pass


def get_rule_catalog():
    return [
        {
            "table": table,
            "rule_id": check["name"],
            "function": check["check"]["function"],
            "arguments": deepcopy(
                check["check"]["arguments"]
            )
        }
        for table, checks in RULES.items()
        for check in checks
    ]


def compile_plan(plan: InsurancePlan):
    compiled = {}
    seen = set()

    for selection in plan.rules:

        key = (
            selection.table,
            selection.rule_id
        )

        if key in seen:
            continue

        approved = {
            check["name"]: check
            for check in RULES[selection.table]
        }

        if selection.rule_id not in approved:
            raise GovernanceError(
                f"Unapproved rule: {key}"
            )

        compiled.setdefault(
            selection.table, []
        ).append(
            deepcopy(approved[selection.rule_id])
        )

        seen.add(key)

    return compiled


def fingerprint(compiled):
    canonical = json.dumps(
        compiled,
        sort_keys=True,
        separators=(",", ":")
    )

    return hashlib.sha256(
        canonical.encode("utf-8")
    ).hexdigest()


def prepare_for_review(plan: InsurancePlan):

    compiled = compile_plan(plan)

    return {
        "status": "PENDING_APPROVAL",
        "plan": plan.model_dump(),
        "compiled_rules": compiled,
        "fingerprint": fingerprint(compiled),
        "duplicates_removed": (
            len(plan.rules)
            - sum(len(v) for v in compiled.values())
        )
    }


def approve_plan(review, approved_fingerprint):

    if review["status"] != "PENDING_APPROVAL":
        raise GovernanceError(
            "Plan is not awaiting approval"
        )

    # Recompile from the approved registry.
    plan = InsurancePlan.model_validate(
        review["plan"]
    )

    compiled = compile_plan(plan)

    actual = fingerprint(compiled)

    if (
        actual != review["fingerprint"]
        or actual != approved_fingerprint
        or actual != fingerprint(
            review["compiled_rules"]
        )
    ):
        raise GovernanceError(
            "Plan changed after review"
        )

    return {
        "status": "APPROVED",
        "plan": plan.model_dump(),
        "compiled_rules": compiled,
        "fingerprint": actual
    }


def get_execution_rules(approval):

    if approval.get("status") != "APPROVED":
        raise GovernanceError(
            "Execution requires approval"
        )

    plan = InsurancePlan.model_validate(
        approval["plan"]
    )

    compiled = compile_plan(plan)

    if (
        fingerprint(compiled)
        != approval["fingerprint"]
        or fingerprint(compiled)
        != fingerprint(
            approval["compiled_rules"]
        )
    ):
        raise GovernanceError(
            "Approved rules were modified"
        )

    return compiled
