import json
import os
import sys
import time

from functools import lru_cache

from quality_agent import Plan


@lru_cache(maxsize=4)
def get_model(endpoint):
    from databricks_langchain import ChatDatabricks

    return ChatDatabricks(
        endpoint=endpoint,
        temperature=0,
        max_tokens=512
    )


def generate_databricks_plan(question, system_prompt):
    endpoint = os.getenv(
        "AI_MODEL",
        "databricks-qwen3-next-80b-a3b-instruct"
    )

    model = get_model(endpoint)

    schema = json.dumps(Plan.model_json_schema())

    messages = [
        (
            "system",
            system_prompt
            + "\nReturn only a JSON object matching "
            + "this schema. No markdown or explanation.\n"
            + schema
        ),
        ("human", question)
    ]

    start = time.perf_counter()

    response = model.invoke(messages)

    elapsed = round(time.perf_counter() - start, 3)

    usage = response.usage_metadata or {}

    metrics = {
        "provider": "databricks",
        "model": endpoint,
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "total_tokens": usage.get("total_tokens"),
        "inference_seconds": elapsed
    }

    print(
        "LLM TELEMETRY:",
        json.dumps(metrics, indent=2),
        file=sys.stderr
    )

    try:
        import mlflow

        span = mlflow.get_current_active_span()

        if span is not None:
            token_usage = {
                k: usage[k]
                for k in [
                    "input_tokens",
                    "output_tokens",
                    "total_tokens"
                ]
                if usage.get(k) is not None
            }

            if token_usage:
                span.set_attribute(
                    "mlflow.chat.tokenUsage",
                    token_usage
                )

            span.set_attributes({
                "llm.provider": "databricks",
                "llm.model": endpoint,
                "llm.inference_seconds": elapsed
            })

    except ImportError:
        pass

    content = response.content

    if not isinstance(content, str):
        raise ValueError("Expected a JSON text response")

    content = content.strip()

    if content.startswith("```"):
        lines = content.splitlines()

        if lines[-1].strip() == "```":
            content = "\n".join(lines[1:-1])

    return Plan.model_validate_json(content)
