import json
import os

from pathlib import Path

from insurance_lab.insurance_planner import (
    generate_insurance_review
)

question = (
    "Check claims for negative amounts "
    "and invalid policy references."
)

expected = {
    ("claims", "claim_amount_validity"),
    ("claims", "claim_policy_integrity")
}

review = generate_insurance_review(question)

print(json.dumps(review, indent=2))

actual = {
    (r["table"], r["rule_id"])
    for r in review["plan"]["rules"]
}

provider = os.getenv("AI_PROVIDER", "ollama")

output = Path("evidence/reports")

output.mkdir(exist_ok=True)

(output / f"insurance_planner_{provider}.json").write_text(
    json.dumps(review, indent=2)
)

assert actual == expected, (
    f"Expected {expected}, received {actual}"
)

assert review["status"] == "PENDING_APPROVAL"

print(f"\n{provider.upper()} INSURANCE PLANNER: PASS")
