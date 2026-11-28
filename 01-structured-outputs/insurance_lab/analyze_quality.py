import json
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "output"

spark = (
    SparkSession.builder
    .master("local[2]")
    .appName("DQX-Quality-Analytics")
    .config("spark.driver.memory", "2g")
    .config("spark.sql.shuffle.partitions", "4")
    .config("spark.ui.enabled", "false")
    .getOrCreate()
)

try:
    spark.sparkContext.setLogLevel("ERROR")

    valid = spark.read.parquet(
        str(OUTPUT / "customers_valid")
    )

    quarantine = spark.read.parquet(
        str(OUTPUT / "customers_quarantine")
    )

    valid_count = valid.count()
    invalid_count = quarantine.count()
    total = valid_count + invalid_count

    errors = quarantine.select(
        "row_id",
        F.explode("_errors").alias("error")
    )

    rule_metrics = (
        errors.groupBy(
            F.col("error.name").alias("rule"),
            F.col("error.function").alias("function")
        )
        .agg(
            F.countDistinct("row_id")
            .alias("failed_records"),
            F.count("*").alias("violations")
        )
        .withColumn(
            "pass_rate_pct",
            F.round(
                (1 - F.col("failed_records") / total)
                * 100, 2
            )
        )
        .orderBy("rule")
    )

    print("===== RULE LEVEL METRICS =====")
    rule_metrics.show(truncate=False)

    distribution = (
        quarantine
        .withColumn(
            "violations_per_record",
            F.size("_errors")
        )
        .groupBy("violations_per_record")
        .count()
        .orderBy("violations_per_record")
    )

    print("===== DEFECT DISTRIBUTION =====")
    distribution.show()

    summary = {
        "table": "customers",
        "input_records": total,
        "valid_records": valid_count,
        "quarantined_records": invalid_count,
        "quality_score_pct": round(
            valid_count / total * 100, 2
        ),
        "total_rule_violations": errors.count(),
        "rule_metrics": [
            r.asDict()
            for r in rule_metrics.collect()
        ],
        "defect_distribution": [
            r.asDict()
            for r in distribution.collect()
        ]
    }

    print(json.dumps(summary, indent=2))

    assert summary["total_rule_violations"] == 300

    expected = {
        "customer_id_completeness": 100,
        "customer_email_validity": 200
    }

    actual = {
        r["rule"]: r["failed_records"]
        for r in summary["rule_metrics"]
    }

    assert actual == expected

    with (OUTPUT / "customer_quality_metrics.json").open("w") as f:
        json.dump(summary, f, indent=2)

    print("QUALITY ANALYTICS: PASS")

finally:
    spark.stop()
