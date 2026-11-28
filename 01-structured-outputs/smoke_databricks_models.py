import json
import os
import time

# Use externally configured Databricks authentication.

from databricks_langchain import ChatDatabricks

MODELS = [
    "databricks-meta-llama-3-1-8b-instruct",
    "databricks-gpt-oss-20b",
    "databricks-qwen3-next-80b-a3b-instruct"
]

results = []

for endpoint in MODELS:

    print("\n" + "=" * 70)
    print("MODEL:", endpoint)
    print("=" * 70)

    start = time.perf_counter()

    try:
        model = ChatDatabricks(
            endpoint=endpoint,
            temperature=0,
            max_tokens=256
        )

        response = model.invoke(
            "What data quality check identifies "
            "missing customer IDs? "
            "Answer in one short sentence."
        )

        result = {
            "model": endpoint,
            "status": "SUCCESS",
            "response": response.content,
            "latency_seconds": round(
                time.perf_counter() - start, 3
            ),
            "usage": getattr(
                response, "usage_metadata", None
            )
        }

    except Exception as e:
        result = {
            "model": endpoint,
            "status": "FAILED",
            "error_type": type(e).__name__,
            "error": str(e),
            "latency_seconds": round(
                time.perf_counter() - start, 3
            )
        }

    results.append(result)
    print(json.dumps(result, indent=2, default=str))

with open("databricks_model_connectivity.json", "w") as f:
    json.dump(results, f, indent=2, default=str)

print("\n===== CONNECTIVITY SUMMARY =====")

for result in results:
    print(
        result["model"],
        result["status"],
        result["latency_seconds"],
        "seconds"
    )

print("\nReport: databricks_model_connectivity.json")
