import json
import os
import time
import urllib.request

from typing import Literal
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator
)


from insurance_lab.ai_rule_compiler import (
    InsurancePlan,
    RuleSelection,
    get_rule_catalog,
    prepare_for_review
)

from governed_agent import (
    validate_request,
    RequestRejected
)


class InsuranceDecision(BaseModel):

    model_config = ConfigDict(extra="forbid")

    decision: Literal[
        "SUPPORTED",
        "UNSUPPORTED",
        "AMBIGUOUS"
    ]

    reason: str = Field(
        min_length=1,
        max_length=500
    )

    rules: list[RuleSelection] = Field(
        max_length=20
    )

    @model_validator(mode="after")
    def validate_decision(self):

        if self.decision == "SUPPORTED":

            if not self.rules:
                raise ValueError(
                    "Supported decisions require rules"
                )

        elif self.rules:

            raise ValueError(
                "Rejected decisions cannot contain rules"
            )

        return self



def build_system_prompt():

    catalog = get_rule_catalog()

    return f"""
You are a governed insurance data quality planner.

Select only rules from the approved catalog.

Do not invent tables, rule IDs, SQL, functions,
thresholds, or arguments.

Select only rules explicitly requested by the user.

DECISION POLICY:

1. SUPPORTED:
   Every requested validation must be directly
   implementable using the approved catalog.

2. UNSUPPORTED:
   At least one requested validation cannot be
   implemented using the approved catalog.

3. AMBIGUOUS:
   The request does not specify a sufficiently
   clear validation requirement.

For UNSUPPORTED or AMBIGUOUS decisions:
- Return an empty rules list.
- Explain the limitation briefly.
- Never substitute a related but different rule.
- Never create a partial plan for a mixed
  supported and unsupported request.

RULE SELECTION POLICY:

- Select the minimum complete set of rules.
- Do not add checks merely because they belong
  to the same table.
- Date validation does not imply uniqueness.
- Repeated or synonymous requirements represent
  one rule, not additional rules.
- A reference to a parent table does not imply
  validating that parent's own foreign keys.
- A request for all foreign key relationships
  across the insurance model includes the three
  approved foreign key rules.
- A generic request to find data problems is
  ambiguous unless the user explicitly requests
  all approved checks.

CAPABILITY BOUNDARIES:

The catalog supports fixed row-level validations,
uniqueness and foreign key existence checks.

It does not support predictive analytics,
fraud classification, arbitrary numeric
thresholds, age calculations, or aggregate
financial reconciliation.

Never approximate unsupported calculations
using available row-level rules.

Before responding, verify that every selected
rule directly satisfies a requested requirement
and that every requested requirement is covered.


Examples:

Missing customer IDs:
customers.customer_id_completeness

Invalid customer emails:
customers.customer_email_validity

Duplicate policy IDs:
policies.policy_id_uniqueness

Invalid policy coverage dates:
policies.policy_date_validity

Policies referencing unknown customers:
policies.policy_customer_integrity

Negative claim amounts:
claims.claim_amount_validity

Invalid claim statuses:
claims.claim_status_validity

Claims referencing unknown policies:
claims.claim_policy_integrity

Negative payment amounts:
payments.payment_amount_validity

Payments referencing unknown claims:
payments.payment_claim_integrity

Approved catalog:
{json.dumps(catalog, indent=2)}

Return only a JSON object matching this schema:
{json.dumps(InsuranceDecision.model_json_schema())}
"""


def parse_response(content):

    content = content.strip()

    if content.startswith("```"):
        lines = content.splitlines()
        content = "\n".join(lines[1:-1])

    return InsuranceDecision.model_validate_json(
        content
    )


def ollama_plan(question, prompt):

    model = os.getenv(
        "INSURANCE_OLLAMA_MODEL",
        "qwen2.5:3b"
    )

    payload = {
        "model": model,
        "stream": False,
        "format": InsuranceDecision.model_json_schema(),
        "options": {
            "temperature": 0
        },
        "messages": [
            {
                "role": "system",
                "content": prompt
            },
            {
                "role": "user",
                "content": question
            }
        ]
    }

    request = urllib.request.Request(
        "http://127.0.0.1:11434/api/chat",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json"
        },
        method="POST"
    )

    with urllib.request.urlopen(
        request, timeout=120
    ) as response:

        result = json.load(response)

    input_tokens = result.get(
        "prompt_eval_count", 0
    )

    output_tokens = result.get(
        "eval_count", 0
    )

    telemetry = {
        "provider": "ollama",
        "model": model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": (
            input_tokens + output_tokens
        )
    }

    return (
        parse_response(
            result["message"]["content"]
        ),
        telemetry
    )


def databricks_plan(question, prompt):

    from databricks_langchain import ChatDatabricks

    endpoint = os.getenv(
        "INSURANCE_DATABRICKS_MODEL",
        "databricks-qwen3-next-80b-a3b-instruct"
    )

    model = ChatDatabricks(
        endpoint=endpoint,
        temperature=0,
        max_tokens=1024
    )

    response = model.invoke([
        ("system", prompt),
        ("human", question)
    ])

    usage = response.usage_metadata or {}

    telemetry = {
        "provider": "databricks",
        "model": endpoint,
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "total_tokens": usage.get("total_tokens")
    }

    return (
        parse_response(response.content),
        telemetry
    )


def generate_insurance_review(question):

    start = time.perf_counter()

    # Reject prohibited requests before LLM invocation.
    validate_request(question)

    provider = os.getenv(
        "AI_PROVIDER", "ollama"
    ).lower()

    prompt = build_system_prompt()

    if provider == "ollama":

        plan, telemetry = ollama_plan(
            question, prompt
        )

    elif provider == "databricks":

        plan, telemetry = databricks_plan(
            question, prompt
        )

    else:

        raise ValueError(
            f"Unsupported provider: {provider}"
        )

    # The deterministic compiler validates
    # every selected rule against the registry.
    if plan.decision != "SUPPORTED":

        raise RequestRejected(
            f"{plan.decision}: {plan.reason}"
        )

    executable_plan = InsurancePlan(
        rules=plan.rules
    )

    review = prepare_for_review(
        executable_plan
    )

    telemetry["duration_seconds"] = round(
        time.perf_counter() - start, 3
    )

    review["request"] = question
    review["telemetry"] = telemetry

    return review
