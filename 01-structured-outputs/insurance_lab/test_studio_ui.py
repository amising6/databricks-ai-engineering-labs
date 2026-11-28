from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = (
    Path(__file__).resolve().parent.parent
    / "app.py"
)


def test_overview_loads():

    app = AppTest.from_file(
        str(APP),
        default_timeout=30
    ).run()

    assert not app.exception


def test_all_pages_load():

    app = AppTest.from_file(
        str(APP),
        default_timeout=30
    ).run()

    for page in [
        "Synthetic Data Generator",
        "AI Rule Builder",
        "Human Approval",
        "Quality Execution",
        "Quality Dashboard",
        "AI Observability",
        "Learn & Reproduce"
    ]:

        app.sidebar.radio[0].set_value(page).run()

        assert not app.exception, page


def test_demo_plan_generation():

    app = AppTest.from_file(
        str(APP),
        default_timeout=30
    ).run()

    app.sidebar.radio[0].set_value(
        "AI Rule Builder"
    ).run()

    app.button[0].click().run()

    assert not app.exception

    assert app.session_state["review"][
        "status"
    ] == "PENDING_APPROVAL"

    assert app.session_state["review"][
        "telemetry"
    ]["live_ai"] is False


def test_approval_and_execution():

    app = AppTest.from_file(
        str(APP),
        default_timeout=60
    ).run()

    app.sidebar.radio[0].set_value(
        "AI Rule Builder"
    ).run()

    app.button[0].click().run()

    app.sidebar.radio[0].set_value(
        "Human Approval"
    ).run()

    app.checkbox[0].check().run()

    app.button[0].click().run()

    assert not app.exception

    assert app.session_state["approval"][
        "status"
    ] == "APPROVED"

    app.sidebar.radio[0].set_value(
        "Quality Execution"
    ).run()

    app.button[0].click().run()

    assert not app.exception

    result = app.session_state["result"]

    assert result["total_records"] == 10000

    assert result["quarantined_records"] == 200

    app.sidebar.radio[0].set_value(
        "Quality Dashboard"
    ).run()

    assert not app.exception
