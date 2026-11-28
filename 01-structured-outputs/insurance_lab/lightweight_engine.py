import csv
import re
import time

from collections import Counter
from decimal import Decimal
from pathlib import Path

from insurance_lab.ai_rule_compiler import (
    get_execution_rules
)

DATA = Path(__file__).resolve().parent / "data"


def execute_lightweight(approval, data_dir=DATA):

    compiled = get_execution_rules(approval)

    start = time.perf_counter()
    data_dir = Path(data_dir)
    frames = {}
    reports = []

    def load(table):

        if table not in frames:
            with (data_dir / f"{table}.csv").open() as f:
                frames[table] = list(csv.DictReader(f))

        return frames[table]

    references = {}
    frequencies = {}

    for table, checks in compiled.items():

        for check in checks:

            function = check["check"]["function"]
            args = check["check"]["arguments"]

            if function == "foreign_key":

                ref = args["ref_df_name"]
                columns = tuple(args["ref_columns"])

                references[(ref, columns)] = {
                    tuple(row[c] for c in columns)
                    for row in load(ref)
                    if all(row[c] for c in columns)
                }

            if function == "is_unique":

                columns = tuple(args["columns"])

                frequencies[(table, columns)] = Counter(
                    tuple(row[c] for c in columns)
                    for row in load(table)
                    if all(row[c] for c in columns)
                )

    def failed(table, row, check):

        name = check["name"]
        function = check["check"]["function"]
        args = check["check"]["arguments"]

        if function == "is_not_null":

            return not row[args["column"]]

        if function == "is_valid_email":

            value = row[args["column"]]

            return not bool(re.fullmatch(
                r"[^@\s]+@[^@\s]+\.[^@\s]+",
                value
            ))

        if function == "is_unique":

            columns = tuple(args["columns"])
            key = tuple(row[c] for c in columns)

            if not all(key):
                return False

            return frequencies[(table, columns)][key] > 1

        if function == "is_not_less_than":

            value = row[args["column"]]

            if not value:
                return False

            return Decimal(value) < Decimal(
                str(args["limit"])
            )

        if function == "foreign_key":

            ref = args["ref_df_name"]
            columns = tuple(args["ref_columns"])

            key = tuple(
                row[c] for c in args["columns"]
            )

            return key not in references[(ref, columns)]

        if name == "policy_date_validity":

            return (
                row["effective_date"]
                >= row["expiration_date"]
            )

        if name == "claim_status_validity":

            return row["claim_status"] not in {
                "OPEN", "CLOSED", "PENDING"
            }

        raise ValueError(
            f"Unsupported approved rule: {name}"
        )

    for table, checks in compiled.items():

        table_start = time.perf_counter()

        rows = load(table)
        counts = Counter()
        quarantined = []

        for row in rows:

            errors = []

            for check in checks:

                if failed(table, row, check):

                    name = check["name"]

                    errors.append(name)
                    counts[name] += 1

            if errors:

                quarantined.append({
                    **row,
                    "_errors": errors
                })

        total = len(rows)
        invalid = len(quarantined)
        valid = total - invalid

        reports.append({
            "table": table,
            "input_records": total,
            "valid_records": valid,
            "quarantined_records": invalid,
            "selected_rules": len(checks),
            "total_rule_violations": sum(counts.values()),
            "quality_score_pct": round(
                100 * valid / total, 4
            ) if total else None,
            "rule_metrics": [
                {
                    "rule": check["name"],
                    "failed_records": counts[check["name"]],
                    "violations": counts[check["name"]],
                    "pass_rate_pct": round(
                        100 * (
                            total - counts[check["name"]]
                        ) / total, 4
                    ) if total else None
                }
                for check in checks
            ],
            "quarantined_row_ids": sorted(
                row["row_id"]
                for row in quarantined
            ),
            "quarantine_sample": quarantined[:100],
            "execution_seconds": round(
                time.perf_counter() - table_start, 3
            )
        })

    return {
        "status": "COMPLETED",
        "execution_engine": "lightweight_python",
        "approval_fingerprint": approval["fingerprint"],
        "total_records": sum(
            r["input_records"] for r in reports
        ),
        "valid_records": sum(
            r["valid_records"] for r in reports
        ),
        "quarantined_records": sum(
            r["quarantined_records"] for r in reports
        ),
        "total_rule_violations": sum(
            r["total_rule_violations"] for r in reports
        ),
        "executed_rules": sum(
            r["selected_rules"] for r in reports
        ),
        "execution_seconds": round(
            time.perf_counter() - start, 3
        ),
        "tables": reports
    }
