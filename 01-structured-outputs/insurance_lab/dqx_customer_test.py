import csv
import inspect
import json
import time

from pathlib import Path

from pyspark.sql import SparkSession
from databricks.sdk import WorkspaceClient
from databricks.labs.dqx.engine import DQEngine

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUTPUT = ROOT / "output"

OUTPUT.mkdir(exist_ok=True)

CHECKS = [
    {
        "name": "customer_id_completeness",
        "criticality": "error",
        "check": {
            "function": "is_not_null",
            "arguments": {
                "column": "customer_id"
            }
        }
    },
    {
        "name": "customer_email_validity",
        "criticality": "error",
        "check": {
            "function": "is_valid_email",
            "arguments": {
                "column": "email"
            }
        }
    }
]

print("===== APPROVED DQX RULES =====")
print(json.dumps(CHECKS, indent=2))

with (OUTPUT / "customer_rules.json").open("w") as f:
    json.dump(CHECKS, f, indent=2)

spark = (
    SparkSession.builder
    .master("local[2]")
    .appName("Insurance-DQX-Customer-Lab")
    .config("spark.driver.memory", "2g")
    .config("spark.sql.shuffle.partitions", "4")
    .config("spark.ui.enabled", "false")
    .getOrCreate()
)

try:
    spark.sparkContext.setLogLevel("ERROR")

    print("\n===== INITIALIZE DQX =====")

    print("Constructor:", inspect.signature(DQEngine))

    params = inspect.signature(DQEngine).parameters

    kwargs = {}

    if "workspace_client" in params:
        kwargs["workspace_client"] = WorkspaceClient()

    if "spark" in params:
        kwargs["spark"] = spark

    engine = DQEngine(**kwargs)

    print("\n===== LOAD SYNTHETIC DATA =====")

    df = (
        spark.read
        .option("header", True)
        .csv(str(DATA / "customers.csv"))
    )

    input_count = df.count()

    assert input_count == 10000

    print("Input records:", input_count)

    print("\n===== VALIDATE RULE METADATA =====")

    validation = engine.validate_checks(CHECKS)

    print(validation)

    print("\n===== EXECUTE DQX =====")

    start = time.perf_counter()

    result = engine.apply_checks_by_metadata_and_split(
        df,
        CHECKS
    )

    valid_df, invalid_df = result[:2]

    valid_df = valid_df.cache()
    invalid_df = invalid_df.cache()

    valid_count = valid_df.count()
    invalid_count = invalid_df.count()

    elapsed = round(
        time.perf_counter() - start, 3
    )

    print("Valid records:", valid_count)
    print("Quarantined records:", invalid_count)

    assert valid_count + invalid_count == input_count

    print("\n===== QUARANTINE SAMPLE =====")

    invalid_df.show(5, truncate=False)

    print("\n===== QUARANTINE SCHEMA =====")

    invalid_df.printSchema()

    print("\n===== GROUND TRUTH COMPARISON =====")

    with (DATA / "defect_manifest.csv").open() as f:
        expected_ids = {
            r["row_id"]
            for r in csv.DictReader(f)
            if r["table"] == "customers"
        }

    detected_ids = {
        r["row_id"]
        for r in invalid_df.select("row_id").collect()
    }

    tp = len(expected_ids & detected_ids)
    fp = len(detected_ids - expected_ids)
    fn = len(expected_ids - detected_ids)
    tn = input_count - tp - fp - fn

    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0

    summary = {
        "table": "customers",
        "engine": "Databricks Labs DQX",
        "input_records": input_count,
        "valid_records": valid_count,
        "quarantined_records": invalid_count,
        "expected_invalid_records": len(expected_ids),
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "true_negatives": tn,
        "precision_pct": round(precision * 100, 2),
        "recall_pct": round(recall * 100, 2),
        "execution_seconds": elapsed,
        "unexpected_row_ids": sorted(
            detected_ids - expected_ids
        ),
        "missed_row_ids": sorted(
            expected_ids - detected_ids
        )
    }

    print(json.dumps(summary, indent=2))

    with (OUTPUT / "customer_dqx_report.json").open("w") as f:
        json.dump(summary, f, indent=2)

    print("\n===== SAVE QUALITY OUTPUTS =====")

    valid_df.write.mode("overwrite").parquet(
        str(OUTPUT / "customers_valid")
    )

    invalid_df.write.mode("overwrite").parquet(
        str(OUTPUT / "customers_quarantine")
    )

    assert fp == 0, "Unexpected quarantined records"
    assert fn == 0, "Expected defects were missed"

    assert valid_count == 9800
    assert invalid_count == 200

    print("\nCUSTOMER DQX TEST: PASS")

finally:
    spark.stop()
