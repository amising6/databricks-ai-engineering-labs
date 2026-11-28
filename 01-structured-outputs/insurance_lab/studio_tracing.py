import os

from contextlib import contextmanager


def tracing_enabled():

    return (
        os.getenv("STUDIO_LOCAL_MODE") == "1"
        and os.getenv("STUDIO_MLFLOW_ENABLED") == "1"
    )


@contextmanager
def trace_stage(
    name,
    workflow_id,
    span_type="CHAIN"
):

    if not tracing_enabled():

        yield None
        return

    import mlflow

    mlflow.set_tracking_uri(
        os.getenv(
            "MLFLOW_TRACKING_URI",
            "http://127.0.0.1:5050"
        )
    )

    mlflow.set_experiment(
        "Governed-Insurance-Quality-Studio"
    )

    with mlflow.start_span(
        name=name,
        span_type=span_type
    ) as span:

        span.set_attribute(
            "workflow_id",
            workflow_id
        )

        yield span


def record_telemetry(span, telemetry):

    if span is None:
        return

    span.set_attribute(
        "provider",
        telemetry.get("provider", "unknown")
    )

    span.set_attribute(
        "model",
        telemetry.get("model") or "none"
    )

    span.set_attribute(
        "planning_seconds",
        telemetry.get("duration_seconds", 0)
    )

    if telemetry.get("provider") != "demo":

        span.set_attribute(
            "mlflow.chat.tokenUsage",
            {
                "input_tokens":
                    telemetry.get("input_tokens") or 0,
                "output_tokens":
                    telemetry.get("output_tokens") or 0,
                "total_tokens":
                    telemetry.get("total_tokens") or 0
            }
        )
