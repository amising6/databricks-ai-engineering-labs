import inspect
import time

from pathlib import Path

from insurance_lab.ai_rule_compiler import (
    get_execution_rules
)

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"


def execute_approved_plan(
    approval, spark, engine, data_dir=DATA
):

    # Verify approval before accessing data.
    compiled = get_execution_rules(approval)

    from pyspark.sql import functions as F

    start = time.perf_counter()
    frames = {}

    def load_table(table):

        if table in frames:
            return frames[table]

        df = (
            spark.read
            .option("header", True)
            .csv(str(Path(data_dir) / f"{table}.csv"))
        )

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

        return df

    refs = {}
    reports = []

    # Load only reference datasets required
    # by the approved rules.
    for checks in compiled.values():

        for check in checks:

            arguments = check["check"]["arguments"]

            ref_name = arguments.get("ref_df_name")

            if ref_name:

                refs[ref_name] = (
                    load_table(ref_name)
                    .select(*arguments["ref_columns"])
                    .dropna()
                    .distinct()
                )

    for table, checks in compiled.items():

        table_start = time.perf_counter()

        df = load_table(table)
        input_count = df.count()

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

            assert (
                valid_count + invalid_count
                == input_count
            ), "Record reconciliation failed"

            errors = invalid.select(
                "row_id",
                F.explode("_errors").alias("error")
            )

            metrics = (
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

            actual = {
                row["rule"]: row.asDict()
                for row in metrics
            }

            rule_metrics = []

            for check in checks:

                name = check["name"]

                metric = actual.get(name, {
                    "rule": name,
                    "failed_records": 0,
                    "violations": 0
                })

                metric["pass_rate_pct"] = round(
                    100 * (
                        input_count
                        - metric["failed_records"]
                    ) / input_count,
                    4
                ) if input_count else None

                rule_metrics.append(metric)

            sample = [
                row.asDict(recursive=True)
                for row in invalid.select(
                    "row_id",
                    "_errors"
                ).limit(10).collect()
            ]

            reports.append({
                "table": table,
                "input_records": input_count,
                "valid_records": valid_count,
                "quarantined_records": invalid_count,
                "selected_rules": len(checks),
                "total_rule_violations": errors.count(),
                "quality_score_pct": round(
                    100 * valid_count / input_count,
                    4
                ) if input_count else None,
                "rule_metrics": rule_metrics,
                "quarantined_row_ids": sorted(
                    row["row_id"]
                    for row in invalid.select(
                        "row_id"
                    ).collect()
                ),
                "quarantine_sample": sample,
                "execution_seconds": round(
                    time.perf_counter() - table_start,
                    3
                )
            })

        finally:

            valid.unpersist()
            invalid.unpersist()

    total = sum(
        r["input_records"] for r in reports
    )

    valid_total = sum(
        r["valid_records"] for r in reports
    )

    return {
        "status": "COMPLETED",
        "approval_fingerprint": approval["fingerprint"],
        "total_records": total,
        "valid_records": valid_total,
        "quarantined_records": total - valid_total,
        "total_rule_violations": sum(
            r["total_rule_violations"]
            for r in reports
        ),
        "executed_rules": sum(
            r["selected_rules"] for r in reports
        ),
        "execution_seconds": round(
            time.perf_counter() - start, 3
        ),
        "tables": reports
    }


def create_local_engine(spark):

    import os

    from databricks.sdk import WorkspaceClient
    from databricks.labs.dqx.engine import DQEngine

    params = inspect.signature(DQEngine).parameters

    kwargs = {}

    if "workspace_client" in params:

        kwargs["workspace_client"] = WorkspaceClient(
            profile=os.getenv(
                "DATABRICKS_CONFIG_PROFILE",
                "alias"
            )
        )

    if "spark" in params:
        kwargs["spark"] = spark

    return DQEngine(**kwargs)
