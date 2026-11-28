import csv
import json
import os
import time

from pathlib import Path

from pyspark.sql import SparkSession

from insurance_lab.insurance_planner import (
    generate_insurance_review
)

from insurance_lab.ai_rule_compiler import (
    approve_plan
)

from insurance_lab.selective_executor import (
    execute_approved_plan,
    create_local_engine
)

ROOT = Path(__file__).resolve().parent

question = (
    "Check claims for negative amounts "
    "and invalid policy references."
)

provider = os.getenv("AI_PROVIDER", "ollama")

start = time.perf_counter()

print("===== GENERATING AI PLAN =====")

review = generate_insurance_review(question)

print(json.dumps(review, indent=2))

expected_rules = {
    ("claims", "claim_amount_validity"),
    ("claims", "claim_policy_integrity")
}

actual_rules = {
    (r["table"], r["rule_id"])
    for r in review["plan"]["rules"]
}

assert actual_rules == expected_rules

print("\n===== HUMAN APPROVAL REQUIRED =====")

answer = input(
    "Approve the displayed rules? Type APPROVE: "
).strip()

if answer != "APPROVE":

    print("EXECUTION CANCELLED")
    raise SystemExit(1)

approval = approve_plan(
    review,
    review["fingerprint"]
)

print("PLAN APPROVED")

spark = (
    SparkSession.builder
    .master("local[2]")
    .appName("Governed-Insurance-AI-Agent")
    .config("spark.driver.memory", "2g")
    .config("spark.sql.shuffle.partitions", "4")
    .config("spark.ui.enabled", "false")
    .getOrCreate()
)

try:

    spark.sparkContext.setLogLevel("ERROR")

    engine = create_local_engine(spark)

    print("\n===== EXECUTING APPROVED RULES =====")

    result = execute_approved_plan(
        approval,
        spark,
        engine
    )

    # Independent expected record set.
    # Exclude status defects because the AI
    # did not select the status validation rule.
    with (ROOT / "data/defect_manifest.csv").open() as f:

        expected_rows = {
            row["row_id"]
            for row in csv.DictReader(f)
            if row["table"] == "claims"
            and row["defect_type"] in {
                "NEGATIVE_AMOUNT",
                "ORPHAN_POLICY"
            }
        }

    actual_rows = set(
        result["tables"][0]["quarantined_row_ids"]
    )

    tp = len(actual_rows & expected_rows)
    fp = len(actual_rows - expected_rows)
    fn = len(expected_rows - actual_rows)

    result["evaluation"] = {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision_pct": round(
            100 * tp / (tp + fp), 2
        ),
        "recall_pct": round(
            100 * tp / (tp + fn), 2
        )
    }

    result["ai_telemetry"] = review["telemetry"]
    result["request"] = question
    result["approval_method"] = "interactive_cli"

    result["total_wall_clock_seconds"] = round(
        time.perf_counter() - start, 3
    )

    assert result["total_records"] == 50000
    assert result["executed_rules"] == 2
    assert result["total_rule_violations"] == 700
    assert result["quarantined_records"] == 600
    assert result["valid_records"] == 49400

    actual_counts = {
        r["rule"]: r["failed_records"]
        for r in result["tables"][0]["rule_metrics"]
    }

    assert actual_counts == {
        "claim_amount_validity": 500,
        "claim_policy_integrity": 200
    }

    assert fp == 0
    assert fn == 0

    output = Path("evidence/reports")
    output.mkdir(exist_ok=True)

    report = output / f"end_to_end_{provider}.json"

    report.write_text(
        json.dumps(
            result,
            indent=2,
            default=str
        )
    )

    summary = {
        k: v for k, v in result.items()
        if k != "tables"
    }

    summary["rule_metrics"] = (
        result["tables"][0]["rule_metrics"]
    )

    print("\n===== END-TO-END RESULTS =====")
    print(json.dumps(summary, indent=2))

    print(f"\n{provider.upper()} END-TO-END: PASS")

finally:

    spark.stop()
