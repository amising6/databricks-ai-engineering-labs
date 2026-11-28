import json
import sys
import urllib.request

from quality_agent import Plan, execute

MODEL = "qwen2.5:3b"
OLLAMA_URL = "http://localhost:11434/api/chat"

SYSTEM_PROMPT = """
You are a data quality planning agent.

Available table: customers

Allowed columns and checks:
- customer_id: not_null, unique
- email: not_null, valid_email

Generate a JSON execution plan.
Use threshold 1.0 unless specified.
Never invent tables, columns or check types.
Do not generate SQL.
"""

SYSTEM_PROMPT += '\nSTRICT SEMANTIC RULES:\n\n1. Generate ONLY checks explicitly requested.\n2. Never add related or recommended checks.\n3. Missing, null, completeness mean not_null.\n4. Duplicate, distinct, uniqueness mean unique.\n5. Email format or email validity mean valid_email.\n6. Missing email means not_null, NOT valid_email.\n7. Missing customer ID means not_null, NOT unique.\n8. Generate multiple checks only when explicitly requested.\n9. Convert percentage thresholds into decimals.\n10. Default threshold is 1.0.\n11. Never repeat an identical check.\n\nEXAMPLES:\n\nRequest: Check missing customer IDs\nExpected: customer_id, not_null, 1.0\n\nRequest: Check duplicate customer IDs\nExpected: customer_id, unique, 1.0\n\nRequest: Check missing email addresses\nExpected: email, not_null, 1.0\n\nRequest: Validate email addresses\nExpected: email, valid_email, 1.0\n\nRequest: Validate emails at 80 percent\nExpected: email, valid_email, 0.8\n\nRequest: Check missing and duplicate customer IDs\nExpected: customer_id, not_null, 1.0\nExpected: customer_id, unique, 1.0\n\nReturn only the structured plan.\n'

def generate_plan(question: str) -> Plan:

    # PROVIDER_ROUTING_V1
    import os

    provider = os.getenv("AI_PROVIDER", "ollama").lower()

    if provider == "databricks":
        from databricks_planner import generate_databricks_plan
        return generate_databricks_plan(
            question, SYSTEM_PROMPT
        )

    if provider != "ollama":
        raise ValueError(f"Unsupported AI provider: {provider}")

    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question}
        ],
        "format": Plan.model_json_schema(),
        "stream": False,
        "options": {"temperature": 0}
    }

    request = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}
    )

    with urllib.request.urlopen(
        request, timeout=120
    ) as response:
        result = json.load(response)

    metrics = {
        "model": result.get("model", MODEL),
        "input_tokens": result.get("prompt_eval_count", 0),
        "output_tokens": result.get("eval_count", 0),
        "total_tokens": (
            result.get("prompt_eval_count", 0)
            + result.get("eval_count", 0)
        ),
        "inference_seconds": round(
            result.get("total_duration", 0) / 1e9, 3
        ),
        "model_load_seconds": round(
            result.get("load_duration", 0) / 1e9, 3
        )
    }

    eval_seconds = result.get("eval_duration", 0) / 1e9

    metrics["tokens_per_second"] = round(
        metrics["output_tokens"] / eval_seconds, 2
    ) if eval_seconds else 0

    print(
        "LLM TELEMETRY:",
        json.dumps(metrics, indent=2),
        file=sys.stderr
    )

    try:
        import mlflow
    except ImportError:
        mlflow = None

    if mlflow is not None:
        span = mlflow.get_current_active_span()

        if span is not None:
            span.set_attribute(
                "mlflow.chat.tokenUsage",
                {
                    "input_tokens": metrics["input_tokens"],
                    "output_tokens": metrics["output_tokens"],
                    "total_tokens": metrics["total_tokens"]
                }
            )

            span.set_attributes({
                "llm.model": metrics["model"],
                "llm.inference_seconds": metrics["inference_seconds"],
                "llm.model_load_seconds": metrics["model_load_seconds"],
                "llm.tokens_per_second": metrics["tokens_per_second"]
            })

    return Plan.model_validate_json(
        result["message"]["content"]
    )


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or (
        "Check customer IDs for missing values "
        "and duplicates, and validate email addresses."
    )

    print("\nUSER REQUEST:")
    print(question)

    plan = generate_plan(question)

    print("\nAI GENERATED PLAN:")
    print(plan.model_dump_json(indent=2))

    results = execute(plan)

    print("\nEXECUTION RESULTS:")
    print(json.dumps(results, indent=2))
