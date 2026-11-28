import csv
import json
import time
import inspect

from collections import Counter
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from databricks.sdk import WorkspaceClient
from databricks.labs.dqx.engine import DQEngine

from rule_registry import RULES

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUTPUT = ROOT / "output"

OUTPUT.mkdir(exist_ok=True)

EXPECTED_COUNTS = {
    "customers": 10000,
    "policies": 25000,
    "claims": 50000,
    "payments": 100000
}

EXPECTED_RULE_COUNTS = {
    "customer_id_completeness": 100,
    "customer_email_validity": 200,
    "policy_id_uniqueness": 200,
    "policy_date_validity": 125,
    "policy_customer_integrity": 50,
    "claim_amount_validity": 500,
    "claim_status_validity": 125,
    "claim_policy_integrity": 200,
    "payment_amount_validity": 500,
    "payment_claim_integrity": 200
}

# Independent ground truth from the generated data.
expected = {table: set() for table in RULES}

with (DATA / "defect_manifest.csv").open() as f:
    for row in csv.DictReader(f):
        expected[row["table"]].add(row["row_id"])

# A uniqueness violation affects both the original
# record and the duplicated record.
with (DATA / "policies.csv").open() as f:
    policies = list(csv.DictReader(f))

policy_counts = Counter(
    row["policy_id"] for row in policies
)

for row in policies:
    if policy_counts[row["policy_id"]] > 1:
        expected["policies"].add(row["row_id"])

spark = (
    SparkSession.builder
    .master("local[2]")
    .appName("Insurance-DQX-Full-Lab")
    .config("spark.driver.memory", "2g")
    .config("spark.sql.shuffle.partitions", "4")
    .config("spark.ui.enabled", "false")
    .getOrCreate()
)

reports = []
all_rule_metrics = []

try:
    spark.sparkContext.setLogLevel("ERROR")

    params = inspect.signature(DQEngine).parameters
    kwargs = {}

    if "workspace_client" in params:
        kwargs["workspace_client"] = WorkspaceClient()

    if "spark" in params:
        kwargs["spark"] = spark

    engine = DQEngine(**kwargs)

    frames = {}

    for table in RULES:
        df = (
            spark.read
            .option("header", True)
            .csv(str(DATA / f"{table}.csv"))
        )

        # Explicit financial and date types.
        for column in df.columns:
            if column.endswith("_amount"):
                df = df.withColumn(
                    column,
                    F.col(column).cast("decimal(18,2)")
                )

            if column.endswith("_date"):
                df = df.withColumn(
                    column,
                    F.to_date(F.col(column))
                )

        frames[table] = df

    # Reference key sets are distinct to avoid
    # multiplying rows during integrity checks.
    refs = {
        "customers": frames["customers"]
            .select("customer_id")
            .dropna().distinct(),

        "policies": frames["policies"]
            .select("policy_id")
            .dropna().distinct(),

        "claims": frames["claims"]
            .select("claim_id")
            .dropna().distinct()
    }

    with (OUTPUT / "insurance_rules.json").open("w") as f:
        json.dump(RULES, f, indent=2)

    for table, checks in RULES.items():

        print("\n" + "=" * 70)
        print("PROCESSING:", table.upper())
        print("=" * 70)

        start = time.perf_counter()

        df = frames[table]
        input_count = df.count()

        assert input_count == EXPECTED_COUNTS[table]

        print("Input records:", input_count)
        print("Rules:", len(checks))
        print("Validation:", engine.validate_checks(checks))

        result = engine.apply_checks_by_metadata_and_split(
            df,
            checks,
            ref_dfs=refs
        )

        valid, invalid = result[:2]

        valid = valid.cache()
        invalid = invalid.cache()

        try:
            valid_count = valid.count()
            invalid_count = invalid.count()

            assert valid_count + invalid_count == input_count

            detected = {
                r["row_id"]
                for r in invalid.select("row_id").collect()
            }

            truth = expected[table]

            tp = len(detected & truth)
            fp = len(detected - truth)
            fn = len(truth - detected)

            precision = tp / (tp + fp) if tp + fp else 0
            recall = tp / (tp + fn) if tp + fn else 0

            errors = invalid.select(
                "row_id",
                F.explode("_errors").alias("error")
            )

            counts = (
                errors.groupBy(
                    F.col("error.name").alias("rule")
                )
                .agg(
                    F.countDistinct("row_id")
                    .alias("failed_records"),
                    F.count("*").alias("violations")
                )
                .collect()
            )

            actual_rule_counts = {
                r["rule"]: r["failed_records"]
                for r in counts
            }

            rule_match = True

            for check in checks:
                name = check["name"]

                actual = actual_rule_counts.get(name, 0)
                target = EXPECTED_RULE_COUNTS[name]

                metric = {
                    "table": table,
                    "rule": name,
                    "expected_failed_records": target,
                    "actual_failed_records": actual,
                    "pass_rate_pct": round(
                        100 * (input_count - actual)
                        / input_count, 4
                    ),
                    "result": (
                        "PASS" if actual == target
                        else "FAIL"
                    )
                }

                if actual != target:
                    rule_match = False

                all_rule_metrics.append(metric)
                print(json.dumps(metric))

            report = {
                "table": table,
                "input_records": input_count,
                "valid_records": valid_count,
                "quarantined_records": invalid_count,
                "expected_invalid_records": len(truth),
                "true_positives": tp,
                "false_positives": fp,
                "false_negatives": fn,
                "precision_pct": round(precision * 100, 2),
                "recall_pct": round(recall * 100, 2),
                "quality_score_pct": round(
                    valid_count / input_count * 100, 4
                ),
                "total_rule_violations": errors.count(),
                "execution_seconds": round(
                    time.perf_counter() - start, 3
                ),
                "unexpected_row_ids": sorted(
                    detected - truth
                ),
                "missed_row_ids": sorted(
                    truth - detected
                ),
                "result": (
                    "PASS"
                    if fp == 0 and fn == 0 and rule_match
                    else "FAIL"
                )
            }

            reports.append(report)

            print(json.dumps(report, indent=2))

            valid.write.mode("overwrite").parquet(
                str(OUTPUT / f"{table}_valid")
            )

            invalid.write.mode("overwrite").parquet(
                str(OUTPUT / f"{table}_quarantine")
            )

        finally:
            valid.unpersist()
            invalid.unpersist()

    print("\n===== INSURANCE QUALITY SCORECARD =====")

    print(
        f"{'Table':12} {'Input':>10} {'Valid':>10} "
        f"{'Quarantine':>12} {'Quality':>10} {'Result':>8}"
    )

    for r in reports:
        print(
            f"{r['table']:12} "
            f"{r['input_records']:10,} "
            f"{r['valid_records']:10,} "
            f"{r['quarantined_records']:12,} "
            f"{r['quality_score_pct']:9.2f}% "
            f"{r['result']:>8}"
        )

    total = sum(r["input_records"] for r in reports)
    valid_total = sum(r["valid_records"] for r in reports)

    summary = {
        "total_records": total,
        "valid_records": valid_total,
        "quarantined_records": total - valid_total,
        "total_rule_violations": sum(
            r["total_rule_violations"] for r in reports
        ),
        "quality_score_pct": round(
            valid_total / total * 100, 4
        ),
        "false_positives": sum(
            r["false_positives"] for r in reports
        ),
        "false_negatives": sum(
            r["false_negatives"] for r in reports
        ),
        "tables": reports
    }

    with (OUTPUT / "insurance_quality_report.json").open("w") as f:
        json.dump(summary, f, indent=2)

    with (OUTPUT / "insurance_rule_metrics.csv").open(
        "w", newline=""
    ) as f:
        writer = csv.DictWriter(
            f, fieldnames=list(all_rule_metrics[0])
        )
        writer.writeheader()
        writer.writerows(all_rule_metrics)

    print("\n===== OVERALL RESULTS =====")

    print(json.dumps({
        k: v for k, v in summary.items()
        if k != "tables"
    }, indent=2))

    assert total == 185000

    assert all(
        r["result"] == "PASS" for r in reports
    ), "One or more quality evaluations failed."

    print("\nFULL INSURANCE DQX TEST: PASS")

finally:
    spark.stop()
