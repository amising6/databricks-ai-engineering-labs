import csv
import json
import statistics
import math
from pathlib import Path

REPORTS = {
    "Local Llama V1":
        "agent_evaluation_v1.csv",
    "Local Llama V2":
        "agent_evaluation_v2.csv",
    "Local Qwen Initial":
        "agent_evaluation_v3_qwen.csv",
    "Local Qwen Unseen":
        "agent_evaluation_unseen_qwen.csv",
    "Databricks Qwen Initial":
        "agent_evaluation_databricks_qwen.csv",
    "Databricks Qwen Unseen":
        "agent_evaluation_databricks_unseen_qwen.csv"
}


def percentile(values, p):
    values = sorted(values)
    index = max(0, math.ceil(p * len(values)) - 1)
    return values[index]


summary = []
outliers = []

for experiment, filename in REPORTS.items():

    with open(filename) as f:
        rows = list(csv.DictReader(f))

    semantic = [
        r for r in rows
        if r["category"].upper() == "SEMANTIC"
    ]

    governance = [
        r for r in rows
        if r["category"].upper() == "GOVERNANCE"
    ]

    latencies = [
        float(r["duration_seconds"])
        for r in semantic
    ]

    passed = sum(
        r["result"].upper() == "PASS"
        for r in rows
    )

    semantic_passed = sum(
        r["result"].upper() == "PASS"
        for r in semantic
    )

    governance_passed = sum(
        r["result"].upper() == "PASS"
        for r in governance
    )

    result = {
        "experiment": experiment,
        "scenarios": len(rows),
        "passed": passed,
        "accuracy_pct": round(
            100 * passed / len(rows), 2
        ),
        "semantic_accuracy_pct": round(
            100 * semantic_passed / len(semantic), 2
        ),
        "governance_accuracy_pct": round(
            100 * governance_passed / len(governance), 2
        ),
        "mean_latency": round(
            statistics.mean(latencies), 3
        ),
        "median_latency": round(
            statistics.median(latencies), 3
        ),
        "p95_latency": round(
            percentile(latencies, 0.95), 3
        ),
        "max_latency": round(max(latencies), 3),
        "total_duration": round(sum(
            float(r["duration_seconds"])
            for r in rows
        ), 3)
    }

    summary.append(result)

    for r in semantic:
        duration = float(r["duration_seconds"])

        if duration > 10:
            outliers.append({
                "experiment": experiment,
                "test_id": r["test_id"],
                "request": r["question"],
                "latency_seconds": duration
            })

print("\n===== BENCHMARK ANALYSIS =====\n")

print(
    f"{'Experiment':27} "
    f"{'Accuracy':>9} "
    f"{'Mean':>8} "
    f"{'Median':>8} "
    f"{'P95':>8} "
    f"{'Max':>8}"
)

print("-" * 80)

for r in summary:
    print(
        f"{r['experiment']:27} "
        f"{r['accuracy_pct']:8.1f}% "
        f"{r['mean_latency']:8.3f} "
        f"{r['median_latency']:8.3f} "
        f"{r['p95_latency']:8.3f} "
        f"{r['max_latency']:8.3f}"
    )

print("\n===== REQUESTS ABOVE 10 SECONDS =====")

for r in outliers:
    print(json.dumps(r, indent=2))

destination = Path("evidence/reports")
destination.mkdir(parents=True, exist_ok=True)

with open(destination / "benchmark_summary.csv", "w") as f:
    writer = csv.DictWriter(
        f, fieldnames=list(summary[0])
    )
    writer.writeheader()
    writer.writerows(summary)

with open(destination / "benchmark_analysis.json", "w") as f:
    json.dump({
        "experiments": summary,
        "slow_requests": outliers
    }, f, indent=2)

print("\nBenchmark reports saved.")
