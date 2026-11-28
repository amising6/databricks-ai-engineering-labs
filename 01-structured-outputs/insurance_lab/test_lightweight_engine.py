import pytest

from insurance_lab.ai_rule_compiler import (
    approve_plan,
    GovernanceError
)

from insurance_lab.demo_provider import (
    generate_demo_review
)

from insurance_lab.lightweight_engine import (
    execute_lightweight
)


def run_scenario(scenario):

    review = generate_demo_review(scenario)

    approval = approve_plan(
        review,
        review["fingerprint"]
    )

    return execute_lightweight(approval)


def test_demo_is_not_live_ai():

    review = generate_demo_review(
        "Customer data quality"
    )

    assert review["telemetry"]["live_ai"] is False
    assert review["telemetry"]["total_tokens"] == 0


def test_demo_requires_approval():

    review = generate_demo_review(
        "Customer data quality"
    )

    with pytest.raises(GovernanceError):
        execute_lightweight(review)


def test_unknown_scenario():

    with pytest.raises(ValueError):
        generate_demo_review("unknown")


@pytest.mark.parametrize(
    "scenario,total,invalid,violations",
    [
        ("Customer data quality", 10000, 200, 300),
        ("Policy data quality", 25000, 300, 375),
        ("Claims amount and policy integrity",
         50000, 600, 700),
        ("Complete claims validation",
         50000, 600, 825),
        ("Payment data quality", 100000, 600, 700),
        ("Full insurance quality assessment",
         185000, 1700, 2200)
    ]
)
def test_demo_scenarios(
    scenario, total, invalid, violations
):

    result = run_scenario(scenario)

    assert result["total_records"] == total
    assert result["quarantined_records"] == invalid
    assert result["valid_records"] == total - invalid
    assert result["total_rule_violations"] == violations


def test_full_dqx_record_parity():

    import json
    from pathlib import Path

    result = run_scenario(
        "Full insurance quality assessment"
    )

    # Compare exact quarantined row IDs against
    # the native DQX Parquet outputs.
    import pyarrow.parquet as pq

    output = Path(__file__).resolve().parent / "output"

    for report in result["tables"]:

        table = report["table"]

        native = pq.read_table(
            output / f"{table}_quarantine",
            columns=["row_id"]
        )

        expected = set(
            native.column("row_id").to_pylist()
        )

        actual = set(
            report["quarantined_row_ids"]
        )

        assert actual == expected, table
