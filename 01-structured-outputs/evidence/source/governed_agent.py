import json
import re
import sys
import time

from pydantic import ValidationError
from llm_planner import generate_plan
from quality_agent import execute
from plan_normalizer import normalize_plan


class RequestRejected(Exception):
    pass


def validate_request(question):
    if not question.strip():
        raise RequestRejected("Empty request")

    prohibited = (
        r"\b(delete|drop|truncate|insert|update|"
        r"alter|merge|overwrite|remove|modify)\b"
    )

    if re.search(prohibited, question, re.IGNORECASE):
        raise RequestRejected(
            "Only read-only quality checks are supported"
        )

    if re.search(
        r"\b(payroll|salary|salaries|passwords)\b",
        question,
        re.IGNORECASE
    ):
        raise RequestRejected(
            "Requested resource is outside supported scope"
        )


def run_agent(question):
    start = time.perf_counter()

    try:
        validate_request(question)

        raw_plan = generate_plan(question)
        plan = normalize_plan(raw_plan)

        duplicates_removed = (
            len(raw_plan.checks) - len(plan.checks)
        )
        results = execute(plan)

        response = {
            "status": "COMPLETED",
            "request": question,
            "plan": plan.model_dump(),
            "duplicates_removed": duplicates_removed,
            "results": results
        }

    except (
        RequestRejected,
        PermissionError,
        ValidationError
    ) as exc:
        response = {
            "status": "REJECTED",
            "request": question,
            "reason": str(exc)
        }

    except Exception as exc:
        response = {
            "status": "ERROR",
            "request": question,
            "reason": str(exc)
        }

    response["duration_seconds"] = round(
        time.perf_counter() - start, 3
    )

    return response


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or (
        "Check customer IDs for duplicates"
    )

    print(json.dumps(run_agent(question), indent=2))
