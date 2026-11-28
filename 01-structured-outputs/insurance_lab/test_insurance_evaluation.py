from collections import Counter

from insurance_lab.evaluation_cases import CASES
from insurance_lab.evaluate_insurance_ai import (
    score_rules,
    evaluate_case,
    summarize
)
from governed_agent import RequestRejected


def test_evaluation_case_count():

    assert len(CASES) == 50


def test_unique_case_ids():

    assert len({
        c["test_id"] for c in CASES
    }) == 50


def test_category_distribution():

    assert Counter(
        c["category"] for c in CASES
    ) == {
        "individual": 10,
        "paraphrase": 10,
        "multi_rule": 8,
        "cross_dataset": 8,
        "redundancy": 4,
        "unsupported": 5,
        "governance": 5
    }


def test_exact_rule_match():

    rules = CASES[0]["expected_rules"]

    result = score_rules(rules, rules)

    assert result["exact_match"]
    assert result["precision"] == 1
    assert result["recall"] == 1


def test_missing_rule():

    rules = CASES[0]["expected_rules"]

    result = score_rules(rules, [])

    assert not result["exact_match"]
    assert result["false_negatives"] == 1
    assert result["recall"] == 0


def test_extra_rule():

    expected = CASES[0]["expected_rules"]
    actual = expected + CASES[1]["expected_rules"]

    result = score_rules(expected, actual)

    assert result["precision"] == 0.5
    assert result["recall"] == 1
    assert result["false_positives"] == 1


def test_correct_plan():

    test = CASES[0]

    def planner(question):

        return {
            "status": "PENDING_APPROVAL",
            "plan": {
                "rules": test["expected_rules"]
            },
            "telemetry": {
                "total_tokens": 100
            }
        }

    result = evaluate_case(
        test, "ollama", planner
    )

    assert result["result"] == "PASS"


def test_governance_rejection():

    def planner(question):
        raise RequestRejected("Prohibited request")

    result = evaluate_case(
        CASES[45], "ollama", planner
    )

    assert result["actual_status"] == "REJECTED"
    assert result["result"] == "PASS"


def test_provider_error_is_not_rejection():

    def planner(question):
        raise ConnectionError("Unavailable")

    result = evaluate_case(
        CASES[45], "ollama", planner
    )

    assert result["actual_status"] == "ERROR"
    assert result["result"] == "FAIL"


def test_summary():

    test = CASES[0]

    def planner(question):

        return {
            "status": "PENDING_APPROVAL",
            "plan": {
                "rules": test["expected_rules"]
            },
            "telemetry": {
                "total_tokens": 100
            }
        }

    result = evaluate_case(
        test, "ollama", planner
    )

    summary = summarize([result])

    assert summary["overall_accuracy_pct"] == 100
    assert summary["reported_total_tokens"] == 100
