import csv
import json
import random

from datetime import date, timedelta
from pathlib import Path
from collections import Counter

random.seed(42)

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)

CUSTOMERS = 10000
POLICIES = 25000
CLAIMS = 50000
PAYMENTS = 100000

BASE_DATE = date(2024, 1, 1)

defects = []


def defect(table, row_id, column, defect_type):
    defects.append({
        "table": table,
        "row_id": row_id,
        "column": column,
        "defect_type": defect_type
    })


def write_csv(name, rows):
    path = DATA / f"{name}.csv"

    with path.open("w", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=list(rows[0])
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"{name:15} {len(rows):>10,} records")


customers = []

for i in range(1, CUSTOMERS + 1):

    row_id = f"CR{i:06d}"
    customer_id = f"C{i:06d}"
    email = f"customer{i}@example.com"

    if i % 100 == 0:
        customer_id = None
        defect(
            "customers", row_id,
            "customer_id", "NULL_ID"
        )

    if i % 50 == 0:
        email = f"invalid-email-{i}"
        defect(
            "customers", row_id,
            "email", "INVALID_EMAIL"
        )

    customers.append({
        "row_id": row_id,
        "customer_id": customer_id,
        "customer_name": f"Synthetic Customer {i}",
        "email": email,
        "country": random.choice(
            ["US", "CA", "GB", "IN"]
        )
    })

write_csv("customers", customers)

valid_customers = [
    r["customer_id"]
    for r in customers
    if r["customer_id"] is not None
]

policies = []

for i in range(1, POLICIES + 1):

    row_id = f"PR{i:06d}"
    policy_id = f"P{i:06d}"
    customer_id = random.choice(valid_customers)

    effective = BASE_DATE + timedelta(
        days=random.randint(0, 365)
    )

    expiration = effective + timedelta(days=365)

    if i % 250 == 0:
        policy_id = f"P{i-1:06d}"
        defect(
            "policies", row_id,
            "policy_id", "DUPLICATE_ID"
        )

    if i % 200 == 0:
        expiration = effective - timedelta(days=30)
        defect(
            "policies", row_id,
            "expiration_date", "INVALID_DATE_RANGE"
        )

    if i % 500 == 0:
        customer_id = "UNKNOWN_CUSTOMER"
        defect(
            "policies", row_id,
            "customer_id", "ORPHAN_CUSTOMER"
        )

    policies.append({
        "row_id": row_id,
        "policy_id": policy_id,
        "customer_id": customer_id,
        "effective_date": effective.isoformat(),
        "expiration_date": expiration.isoformat(),
        "premium_amount": round(
            random.uniform(500, 25000), 2
        ),
        "policy_status": "ACTIVE"
    })

write_csv("policies", policies)

valid_policies = [
    r for r in policies
    if r["effective_date"] < r["expiration_date"]
    and r["customer_id"] != "UNKNOWN_CUSTOMER"
]

claims = []

for i in range(1, CLAIMS + 1):

    row_id = f"CLR{i:06d}"
    claim_id = f"CL{i:06d}"

    policy = random.choice(valid_policies)

    policy_id = policy["policy_id"]

    claim_date = date.fromisoformat(
        policy["effective_date"]
    ) + timedelta(days=random.randint(1, 300))

    amount = round(
        random.uniform(100, 100000), 2
    )

    status = random.choice(
        ["OPEN", "CLOSED", "PENDING"]
    )

    if i % 100 == 0:
        amount = -amount
        defect(
            "claims", row_id,
            "claim_amount", "NEGATIVE_AMOUNT"
        )

    if i % 250 == 0:
        policy_id = "UNKNOWN_POLICY"
        defect(
            "claims", row_id,
            "policy_id", "ORPHAN_POLICY"
        )

    if i % 400 == 0:
        status = "INVALID"
        defect(
            "claims", row_id,
            "claim_status", "INVALID_STATUS"
        )

    claims.append({
        "row_id": row_id,
        "claim_id": claim_id,
        "policy_id": policy_id,
        "claim_date": claim_date.isoformat(),
        "claim_amount": amount,
        "claim_status": status
    })

write_csv("claims", claims)

valid_claims = [
    r for r in claims
    if r["claim_amount"] > 0
    and r["policy_id"] != "UNKNOWN_POLICY"
    and r["claim_status"] != "INVALID"
]

payments = []

for i in range(1, PAYMENTS + 1):

    row_id = f"PYR{i:06d}"
    claim = random.choice(valid_claims)

    claim_id = claim["claim_id"]

    amount = round(
        claim["claim_amount"] * 0.05, 2
    )

    payment_date = date.fromisoformat(
        claim["claim_date"]
    ) + timedelta(days=15)

    if i % 200 == 0:
        amount = -amount
        defect(
            "payments", row_id,
            "payment_amount", "NEGATIVE_AMOUNT"
        )

    if i % 500 == 0:
        claim_id = "UNKNOWN_CLAIM"
        defect(
            "payments", row_id,
            "claim_id", "ORPHAN_CLAIM"
        )

    payments.append({
        "row_id": row_id,
        "payment_id": f"PAY{i:06d}",
        "claim_id": claim_id,
        "payment_date": payment_date.isoformat(),
        "payment_amount": amount,
        "payment_status": "PROCESSED"
    })

write_csv("payments", payments)
write_csv("defect_manifest", defects)

counts = Counter(
    (d["table"], d["defect_type"])
    for d in defects
)

summary = {
    "seed": 42,
    "total_business_records": (
        CUSTOMERS + POLICIES + CLAIMS + PAYMENTS
    ),
    "total_injected_defects": len(defects),
    "distinct_injected_defect_rows": len({
        (d["table"], d["row_id"])
        for d in defects
    }),
    "defects": [
        {
            "table": table,
            "defect_type": kind,
            "count": count
        }
        for (table, kind), count
        in sorted(counts.items())
    ]
}

with (DATA / "dataset_summary.json").open("w") as f:
    json.dump(summary, f, indent=2)

print("\n===== DATASET SUMMARY =====")
print(json.dumps(summary, indent=2))
