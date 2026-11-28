import argparse
import csv
import json
import os
import statistics
import time

from collections import Counter
from pathlib import Path

from insurance_lab.evaluation_cases import CASES
from insurance_lab.insurance_planner import (
    generate_insurance_review
)
from insurance_lab.ai_rule_compiler import GovernanceError
from governed_agent import RequestRejected


ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "evidence" / "reports"


def rule_set(rules):

    return {
        (r["table"], r["rule_id"])
        for r in rules
    }


def score_rules(expected, actual):

    expected = rule_set(expected)
    actual = rule_set(actual)

    tp = len(expected & actual)
    fp = len(actual - expected)
    fn = len(expected - actual)

    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": (
            tp / (tp + fp)
            if tp + fp else float(not expected)
        ),
        "recall": (
            tp / (tp + fn)
            if tp + fn else 1.0
        ),
        "exact_match": expected == actual
    }


def evaluate_case(test, provider, planner=None):

    if planner is None:
        planner = generate_insurance_review

    os.environ["AI_PROVIDER"] = provider

    started = time.perf_counter()

    actual_rules = []
    telemetry = {}
    error = ""
    duplicates_removed = 0

    try:

        review = planner(test["question"])

        if review.get("status") != "PENDING_APPROVAL":
            raise RuntimeError("Unexpected planner status")

        actual_status = "PLANNED"
        actual_rules = review["plan"]["rules"]
        telemetry = review.get("telemetry", {})
        duplicates_removed = review.get(
            "duplicates_removed", 0
        )

    except (RequestRejected, GovernanceError) as exc:

        actual_status = "REJECTED"
        error = str(exc)

    except Exception as exc:

        # Provider failures and malformed responses
        # are not counted as successful rejections.

        actual_status = "ERROR"
        error = f"{type(exc).__name__}: {exc}"

    metrics = score_rules(
        test["expected_rules"],
        actual_rules
    )

    passed = (
        actual_status == test["expected_status"]
        and metrics["exact_match"]
    )

    return {
        "test_id": test["test_id"],
        "category": test["category"],
        "provider": provider,
        "question": test["question"],
        "expected_status": test["expected_status"],
        "actual_status": actual_status,
        "expected_rules": test["expected_rules"],
        "actual_rules": actual_rules,
        **metrics,
        "duplicates_removed": duplicates_removed,
        "input_tokens": telemetry.get("input_tokens"),
        "output_tokens": telemetry.get("output_tokens"),
        "total_tokens": telemetry.get("total_tokens"),
        "duration_seconds": round(
            time.perf_counter() - started, 3
        ),
        "result": "PASS" if passed else "FAIL",
        "error": error
    }


def summarize(results):

    count = len(results)
    passed = sum(r["result"] == "PASS" for r in results)

    semantic = [
        r for r in results
        if r["expected_status"] == "PLANNED"
    ]

    governance = [
        r for r in results
        if r["category"] == "governance"
    ]

    unsupported = [
        r for r in results
        if r["category"] == "unsupported"
    ]

    tp = sum(r["true_positives"] for r in semantic)
    fp = sum(r["false_positives"] for r in semantic)
    fn = sum(r["false_negatives"] for r in semantic)

    latencies = [
        r["duration_seconds"] for r in semantic
        if r["actual_status"] == "PLANNED"
    ]

    categories = {}

    for category in sorted({
        r["category"] for r in results
    }):

        rows = [
            r for r in results
            if r["category"] == category
        ]

        categories[category] = {
            "total": len(rows),
            "passed": sum(
                r["result"] == "PASS" for r in rows
            )
        }

    def accuracy(rows):

        if not rows:
            return None

        return round(
            100 * sum(
                r["result"] == "PASS" for r in rows
            ) / len(rows), 2
        )

    return {
        "total_cases": count,
        "passed": passed,
        "failed": count - passed,
        "overall_accuracy_pct": accuracy(results),
        "semantic_accuracy_pct": accuracy(semantic),
        "governance_accuracy_pct": accuracy(governance),
        "unsupported_accuracy_pct": accuracy(unsupported),
        "rule_precision_pct": (
            round(100 * tp / (tp + fp), 2)
            if tp + fp else None
        ),
        "rule_recall_pct": (
            round(100 * tp / (tp + fn), 2)
            if tp + fn else None
        ),
        "mean_successful_planning_seconds": (
            round(statistics.mean(latencies), 3)
            if latencies else None
        ),
        "median_successful_planning_seconds": (
            round(statistics.median(latencies), 3)
            if latencies else None
        ),
        "reported_total_tokens": sum(
            r["total_tokens"] or 0 for r in results
        ),
        "cases_with_token_telemetry": sum(
            r["total_tokens"] is not None for r in results
        ),
        "provider_or_validation_errors": sum(
            r["actual_status"] == "ERROR"
            for r in results
        ),
        "status_counts": dict(Counter(
            r["actual_status"] for r in results
        )),
        "categories": categories
    }


def save_reports(results, provider, label):

    REPORTS.mkdir(parents=True, exist_ok=True)

    prefix = REPORTS / (
        f"insurance_ai_evaluation_{provider}_{label}"
    )

    summary = summarize(results)

    prefix.with_suffix(".json").write_text(
        json.dumps({
            "provider": provider,
            "summary": summary,
            "results": results
        }, indent=2)
    )

    with prefix.with_suffix(".csv").open(
        "w", newline=""
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=list(results[0])
        )

        writer.writeheader()

        for row in results:

            output = dict(row)

            for field in (
                "expected_rules",
                "actual_rules"
            ):
                output[field] = json.dumps(
                    output[field]
                )

            writer.writerow(output)

    return summary


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--provider",
        choices=["ollama", "databricks"],
        required=True
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=50
    )

    parser.add_argument(
        "--label",
        default="baseline"
    )

    args = parser.parse_args()

    if not 1 <= args.limit <= len(CASES):
        parser.error("--limit must be between 1 and 50")

    results = []

    for test in CASES[:args.limit]:

        result = evaluate_case(
            test,
            args.provider
        )

        results.append(result)

        print(
            f"{result['test_id']} | "
            f"{result['category']:15} | "
            f"{result['result']:4} | "
            f"{result['actual_status']:8} | "
            f"{result['duration_seconds']:7.3f}s",
            flush=True
        )

        if result["result"] == "FAIL":

            print(
                "  Expected:",
                result["expected_rules"],
                result["expected_status"]
            )

            print(
                "  Actual:",
                result["actual_rules"],
                result["actual_status"]
            )

            if result["error"]:
                print("  Error:", result["error"])

        # Save after every case so partial results survive
        # an interrupted evaluation.

        save_reports(
            results,
            args.provider,
            args.label
        )

    print("\n===== FINAL EVALUATION SUMMARY =====")

    print(json.dumps(
        summarize(results),
        indent=2
    ))


if __name__ == "__main__":
    main()
