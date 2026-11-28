import json
import os
import subprocess
import sys
import tempfile
import time

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from insurance_lab.ai_rule_compiler import (
    approve_plan,
    get_rule_catalog
)

from insurance_lab.demo_provider import (
    SCENARIOS,
    generate_demo_review
)

from insurance_lab.lightweight_engine import (
    execute_lightweight
)

from insurance_lab.audit import (
    new_workflow_id,
    create_event,
    create_run_record,
    export_audit
)

from insurance_lab.studio_tracing import (
    trace_stage,
    record_telemetry,
    tracing_enabled
)

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "evidence/reports"

LOCAL_MODE = (
    os.getenv("STUDIO_LOCAL_MODE", "0") == "1"
)

st.set_page_config(
    page_title="Governed AI Data Quality Studio",
    page_icon="🛡️",
    layout="wide"
)

st.markdown("""
<style>
.block-container {
    padding-top: 2rem;
    max-width: 1450px;
}
[data-testid="stMetric"] {
    background: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    padding: 16px;
}
[data-testid="stSidebar"] {
    border-right: 1px solid #E2E8F0;
}
</style>
""", unsafe_allow_html=True)


if "audit_events" not in st.session_state:
    st.session_state.audit_events = []

if "execution_history" not in st.session_state:
    st.session_state.execution_history = []

if "workflow_id" not in st.session_state:
    st.session_state.workflow_id = new_workflow_id()


def audit_event(action, status, **details):

    st.session_state.audit_events.append(
        create_event(
            st.session_state.workflow_id,
            action,
            status,
            **details
        )
    )


def begin_workflow():

    reset_workflow()

    st.session_state.workflow_id = (
        new_workflow_id()
    )


def traced_plan(generator, request):

    with trace_stage(
        "insurance_quality_planning",
        st.session_state.workflow_id,
        "CHAIN"
    ) as span:

        review = generator(request)

        record_telemetry(
            span,
            review["telemetry"]
        )

        if span is not None:

            span.set_outputs({
                "plan": review["plan"],
                "fingerprint": review["fingerprint"]
            })

        audit_event(
            "PLAN_GENERATED",
            "SUCCESS",
            provider=review["telemetry"]["provider"],
            fingerprint=review["fingerprint"]
        )

        return review


def read_json(name):

    path = REPORTS / name

    if path.exists():
        return json.loads(path.read_text())

    return None


def reset_workflow():

    for key in [
        "review",
        "approval",
        "result",
        "approval_time"
    ]:
        st.session_state.pop(key, None)


def data_directory():

    return Path(
        st.session_state.get(
            "data_dir",
            str(ROOT / "insurance_lab/data")
        )
    )


def dataset_ready():

    return all(
        (data_directory() / f"{table}.csv").exists()
        for table in [
            "customers",
            "policies",
            "claims",
            "payments"
        ]
    )


def generate_dataset():

    # Isolate generated files per browser session.
    workspace = tempfile.TemporaryDirectory(
        prefix="insurance-studio-"
    )

    target = Path(workspace.name)

    generator = (
        ROOT / "insurance_lab/generate_data.py"
    )

    script = target / "generate_data.py"

    script.write_text(generator.read_text())

    try:

        completed = subprocess.run(
            [sys.executable, str(script)],
            cwd=target,
            capture_output=True,
            text=True,
            timeout=120,
            check=True
        )

        generated = target / "data"

        if not all(
            (generated / f"{table}.csv").exists()
            for table in [
                "customers",
                "policies",
                "claims",
                "payments"
            ]
        ):
            raise RuntimeError(
                "Dataset generation incomplete"
            )

    except Exception:

        workspace.cleanup()
        raise

    previous = st.session_state.get(
        "dataset_workspace"
    )

    if previous:
        previous.cleanup()

    st.session_state.dataset_workspace = workspace
    st.session_state.data_dir = str(generated)
    st.session_state.generator_output = completed.stdout

    reset_workflow()


def display_metrics(result):

    total = result["total_records"]
    valid = result["valid_records"]

    quality = (
        100 * valid / total if total else 0
    )

    cols = st.columns(4)

    cols[0].metric(
        "Records processed",
        f"{total:,}"
    )

    cols[1].metric(
        "Valid records",
        f"{valid:,}"
    )

    cols[2].metric(
        "Quarantined",
        f"{result['quarantined_records']:,}"
    )

    cols[3].metric(
        "Quality score",
        f"{quality:.2f}%"
    )


def display_results(result):

    display_metrics(result)

    cols = st.columns(3)

    cols[0].metric(
        "Executed rules",
        result["executed_rules"]
    )

    cols[1].metric(
        "Rule violations",
        f"{result['total_rule_violations']:,}"
    )

    cols[2].metric(
        "Execution duration",
        f"{result['execution_seconds']:.3f}s"
    )

    tables = pd.DataFrame([
        {
            "Dataset": r["table"],
            "Input": r["input_records"],
            "Valid": r["valid_records"],
            "Quarantine": r["quarantined_records"],
            "Quality (%)": r["quality_score_pct"]
        }
        for r in result["tables"]
    ])

    st.subheader("Dataset scorecard")

    st.dataframe(
        tables,
        hide_index=True,
        use_container_width=True
    )

    left, right = st.columns(2)

    with left:

        fig = px.bar(
            tables,
            x="Dataset",
            y="Quarantine",
            color="Dataset",
            title="Quarantined records"
        )

        fig.update_layout(showlegend=False)

        st.plotly_chart(
            fig,
            use_container_width=True
        )

    with right:

        fig = px.bar(
            tables,
            x="Dataset",
            y="Quality (%)",
            title="Quality by dataset"
        )

        fig.update_yaxes(range=[0, 100])

        st.plotly_chart(
            fig,
            use_container_width=True
        )

    st.subheader("Rule-level metrics")

    rules = pd.DataFrame([
        {
            "Dataset": table["table"],
            **rule
        }
        for table in result["tables"]
        for rule in table["rule_metrics"]
    ])

    st.dataframe(
        rules,
        hide_index=True,
        use_container_width=True
    )

    st.download_button(
        "Download rule metrics CSV",
        rules.to_csv(index=False),
        "quality_rule_metrics.csv",
        "text/csv"
    )

    st.subheader("Quarantine explorer")

    for table in result["tables"]:

        with st.expander(
            f"{table['table'].title()} — "
            f"{table['quarantined_records']:,} records"
        ):

            st.caption(
                "Preview of quarantined records."
            )

            st.dataframe(
                pd.DataFrame(
                    table["quarantine_sample"]
                ).astype(str),
                use_container_width=True
            )

            ids = pd.DataFrame({
                "row_id": table["quarantined_row_ids"]
            })

            st.download_button(
                "Download quarantined row IDs",
                ids.to_csv(index=False),
                f"{table['table']}_quarantine_ids.csv",
                "text/csv",
                key=f"download_{table['table']}"
            )

    st.download_button(
        "Download complete execution report",
        json.dumps(result, indent=2, default=str),
        "quality_execution_report.json",
        "application/json"
    )


st.sidebar.title("Data Engineering Copilot")

st.sidebar.caption(
    "Databricks AI Engineering Labs · Lab 01"
)

page = st.sidebar.radio(
    "Workspace",
    [
        "Overview",
        "Synthetic Data Generator",
        "AI Rule Builder",
        "Human Approval",
        "Quality Execution",
        "Quality Dashboard",
        "AI Observability",
        "Execution History",
        "Learn & Reproduce"
    ],
    key="workspace_page"
)

st.sidebar.divider()

if LOCAL_MODE:
    st.sidebar.success("Local advanced mode")
else:
    st.sidebar.info("Credential-free public mode")

st.sidebar.caption(
    "Synthetic data only. No production access."
)

for name, label in [
    ("review", "Plan generated"),
    ("approval", "Plan approved"),
    ("result", "Execution completed")
]:

    if name in st.session_state:
        st.sidebar.write(f"✓ {label}")
    else:
        st.sidebar.write(f"○ {label}")

st.sidebar.link_button(
    "Data Engineering Copilot",
    "https://dataengineeringcopilot.com"
)

st.title("Governed AI Data Quality Studio")

st.caption(
    "Structured AI planning · Human approval · "
    "Deterministic quality execution"
)


if page == "Overview":

    st.subheader("Engineering benchmark")

    st.info(
        "Historical verified benchmark results. "
        "Use Quality Execution to perform a new run."
    )

    benchmark = read_json(
        "lightweight_benchmark.json"
    )

    if benchmark:

        display_metrics(benchmark)

        scorecard = pd.DataFrame([
            {
                "Dataset": r["table"],
                "Records": r["input_records"],
                "Quarantined": r["quarantined_records"],
                "Quality (%)": r["quality_score_pct"]
            }
            for r in benchmark["tables"]
        ])

        st.dataframe(
            scorecard,
            hide_index=True,
            use_container_width=True
        )

    a, b, c = st.columns(3)

    a.metric("Verified regression tests", "58")
    b.metric("Approved quality rules", "10")
    c.metric("Verified live AI providers", "2")

    st.subheader("Architecture")

    st.graphviz_chart("""
digraph {
    rankdir=TB
    node [shape=box style="rounded,filled"
          fillcolor="#EFF6FF" color="#93C5FD"]
    A [label="Business requirement"]
    B [label="Demo scenario / Ollama / Databricks"]
    C [label="Pydantic structured plan"]
    D [label="Approved rule compiler"]
    E [label="Human approval"]
    F [label="Python engine / Native DQX"]
    G [label="Quality analytics and quarantine"]
    A -> B -> C -> D -> E -> F -> G
}
""")

    st.subheader("Operating modes")

    st.table(pd.DataFrame([
        {
            "Mode": "Public demo",
            "Planning": "Predefined scenarios",
            "Execution": "Python"
        },
        {
            "Mode": "Local Ollama",
            "Planning": "Live LLM",
            "Execution": "Python or native DQX"
        },
        {
            "Mode": "Databricks AI",
            "Planning": "Live hosted LLM",
            "Execution": "Python or native DQX"
        }
    ]))


elif page == "Synthetic Data Generator":

    st.subheader("Generate realistic insurance data")

    st.write(
        "Reproduce the deterministic insurance dataset "
        "with random seed 42 and controlled defects."
    )

    st.table(pd.DataFrame([
        ["Customers", 10000, "Customer master"],
        ["Policies", 25000, "Customer references"],
        ["Claims", 50000, "Policy references"],
        ["Payments", 100000, "Claim references"]
    ], columns=[
        "Dataset",
        "Records",
        "Relationship"
    ]))

    st.graphviz_chart("""
digraph {
    rankdir=LR
    Customers -> Policies [label="1:N"]
    Policies -> Claims [label="1:N"]
    Claims -> Payments [label="1:N"]
}
""")

    if st.button(
        "Generate 185,000 synthetic records",
        type="primary"
    ):

        try:

            with st.spinner(
                "Generating synthetic insurance data..."
            ):
                generate_dataset()

            st.success("Dataset generated successfully.")

        except Exception as error:

            st.error(
                f"Generation failed: {type(error).__name__}"
            )

    if dataset_ready():

        st.success("Synthetic datasets are ready.")

        summary_path = (
            data_directory() / "dataset_summary.json"
        )

        if summary_path.exists():

            summary = json.loads(
                summary_path.read_text()
            )

            a, b, c = st.columns(3)

            a.metric(
                "Business records",
                f"{summary['total_business_records']:,}"
            )

            b.metric(
                "Injected defects",
                f"{summary['total_injected_defects']:,}"
            )

            c.metric(
                "Injected defect rows",
                f"{summary['distinct_injected_defect_rows']:,}"
            )

            st.dataframe(
                pd.DataFrame(summary["defects"]),
                hide_index=True,
                use_container_width=True
            )

        table = st.selectbox(
            "Preview dataset",
            [
                "customers",
                "policies",
                "claims",
                "payments"
            ]
        )

        st.dataframe(
            pd.read_csv(
                data_directory() / f"{table}.csv",
                nrows=25
            ),
            use_container_width=True
        )

    else:

        st.warning(
            "Generate the synthetic datasets to continue."
        )


elif page == "AI Rule Builder":

    st.subheader("Create a governed quality plan")

    modes = ["Public demo — predefined scenarios"]

    if LOCAL_MODE:

        modes += [
            "Live Ollama",
            "Live Databricks"
        ]

    mode = st.selectbox("Planning provider", modes)

    if mode.startswith("Public"):

        st.info(
            "Demo mode uses predefined rule selections. "
            "No live LLM is invoked."
        )

        scenario = st.selectbox(
            "Business quality requirement",
            list(SCENARIOS)
        )

        if st.button(
            "Generate quality plan",
            type="primary"
        ):

            begin_workflow()

            st.session_state.review = traced_plan(
                generate_demo_review,
                scenario
            )

            st.rerun()

            st.success(
                "Plan generated. Open Human Approval."
            )

    else:

        question = st.text_area(
            "Business quality requirement",
            value=(
                "Check claims for negative amounts "
                "and invalid policy references."
            ),
            max_chars=2000
        )

        if st.button(
            "Generate AI quality plan",
            type="primary"
        ):

            begin_workflow()

            try:

                from insurance_lab.insurance_planner import (
                    generate_insurance_review
                )

                os.environ["AI_PROVIDER"] = (
                    "ollama"
                    if mode == "Live Ollama"
                    else "databricks"
                )

                with st.spinner(
                    "Generating governed AI plan..."
                ):

                    st.session_state.review = (
                        traced_plan(
                            generate_insurance_review,
                            question
                        )
                    )

                st.rerun()

            except Exception as error:

                st.error(
                    f"Planning rejected or failed: {error}"
                )

    if "review" in st.session_state:

        review = st.session_state.review

        st.subheader("Selected rules")

        st.dataframe(
            pd.DataFrame(review["plan"]["rules"]),
            hide_index=True,
            use_container_width=True
        )

        with st.expander("Structured plan JSON"):

            st.json(review["plan"])

    with st.expander("Approved rule catalog"):

        st.json(get_rule_catalog())


elif page == "Human Approval":

    st.subheader("Review and authorize execution")

    review = st.session_state.get("review")

    if not review:

        st.warning(
            "Generate a quality plan first."
        )

    else:

        st.write("Request:", review["request"])

        st.dataframe(
            pd.DataFrame(review["plan"]["rules"]),
            hide_index=True,
            use_container_width=True
        )

        st.caption("Plan fingerprint")

        st.code(review["fingerprint"])

        with st.expander(
            "Inspect compiled DQX metadata",
            expanded=True
        ):

            st.json(review["compiled_rules"])

        if "approval" in st.session_state:

            st.success("Current plan approved.")

        else:

            confirmed = st.checkbox(
                "I have reviewed the selected rules.",
                key=f"confirm_{review['fingerprint']}"
            )

            if st.button(
                "Approve quality plan",
                disabled=not confirmed,
                type="primary"
            ):

                with trace_stage(
                    "insurance_quality_approval",
                    st.session_state.workflow_id
                ) as span:

                    st.session_state.approval = (
                        approve_plan(
                            review,
                            review["fingerprint"]
                        )
                    )

                    if span is not None:
                        span.set_outputs({
                            "status": "APPROVED",
                            "fingerprint":
                                review["fingerprint"]
                        })

                audit_event(
                    "PLAN_APPROVED",
                    "SUCCESS",
                    fingerprint=review["fingerprint"]
                )

                st.session_state.approval_time = (
                    time.time()
                )

                st.rerun()

        if st.button("Reject and discard plan"):

            audit_event(
                "PLAN_DISCARDED",
                "SUCCESS",
                fingerprint=review["fingerprint"]
            )

            reset_workflow()

            st.rerun()


elif page == "Quality Execution":

    st.subheader("Execute approved quality rules")

    approval = st.session_state.get("approval")

    if not approval:

        st.warning(
            "Human approval is required."
        )

    elif not dataset_ready():

        st.warning(
            "Generate the synthetic dataset first."
        )

    else:

        engines = ["Lightweight Python"]

        if LOCAL_MODE:

            engines.append("Native Spark + DQX")

        engine_name = st.selectbox(
            "Execution engine",
            engines
        )

        st.json(approval["plan"])

        if st.button(
            "Execute approved rules",
            type="primary"
        ):

            st.session_state.pop("result", None)

            try:

                with st.spinner(
                    "Executing quality rules..."
                ):

                    if engine_name == "Lightweight Python":

                        with trace_stage(
                            "insurance_python_execution",
                            st.session_state.workflow_id,
                            "TOOL"
                        ) as span:

                            result = execute_lightweight(
                                approval,
                                data_dir=data_directory()
                            )

                            if span is not None:
                                span.set_outputs({
                                    "records":
                                        result["total_records"],
                                    "quarantined":
                                        result["quarantined_records"]
                                })

                    else:

                        from pyspark.sql import SparkSession

                        from insurance_lab.selective_executor import (
                            create_local_engine,
                            execute_approved_plan
                        )

                        spark = (
                            SparkSession.builder
                            .master("local[2]")
                            .appName("QualityStudio")
                            .config(
                                "spark.driver.memory",
                                "2g"
                            )
                            .config(
                                "spark.sql.shuffle.partitions",
                                "4"
                            )
                            .config(
                                "spark.ui.enabled",
                                "false"
                            )
                            .getOrCreate()
                        )

                        try:

                            with trace_stage(
                                "insurance_dqx_execution",
                                st.session_state.workflow_id,
                                "TOOL"
                            ) as span:

                                result = execute_approved_plan(
                                    approval,
                                    spark,
                                    create_local_engine(spark),
                                    data_dir=data_directory()
                                )

                                if span is not None:
                                    span.set_outputs({
                                        "records":
                                            result["total_records"],
                                        "quarantined":
                                            result["quarantined_records"],
                                        "violations":
                                            result["total_rule_violations"]
                                    })

                            result["execution_engine"] = (
                                "native_dqx"
                            )

                        finally:

                            spark.stop()

                    result["ai_telemetry"] = (
                        st.session_state.review["telemetry"]
                    )

                    run = create_run_record(
                        st.session_state.workflow_id,
                        st.session_state.review,
                        approval,
                        result
                    )

                    result["run_id"] = run["run_id"]

                    st.session_state.execution_history.append(
                        run
                    )

                    audit_event(
                        "QUALITY_EXECUTION",
                        "SUCCESS",
                        run_id=run["run_id"],
                        engine=result["execution_engine"],
                        records=result["total_records"],
                        quarantined=result["quarantined_records"]
                    )

                    st.session_state.result = result

                st.rerun()

            except Exception as error:

                if LOCAL_MODE:

                    st.error(str(error))

                else:

                    st.error(
                        "Execution failed. "
                        "Regenerate the dataset and retry."
                    )

        if "result" in st.session_state:

            display_metrics(st.session_state.result)


elif page == "Quality Dashboard":

    st.subheader("Quality execution results")

    result = st.session_state.get("result")

    if not result:

        st.warning(
            "Execute an approved plan to view live results."
        )

    else:

        st.caption(
            f"Live execution engine: "
            f"{result['execution_engine']}"
        )

        display_results(result)


elif page == "AI Observability":

    st.subheader("Model usage and performance")

    if tracing_enabled():

        st.success("MLflow tracing enabled")

        st.caption(
            "Experiment: Governed-Insurance-Quality-Studio"
        )

        st.link_button(
            "Open local MLflow",
            "http://127.0.0.1:5050"
        )

    else:

        st.caption(
            "MLflow tracing is disabled in this session."
        )

    review = st.session_state.get("review")

    if review:

        telemetry = review["telemetry"]

        st.write(
            "Current planning provider:",
            telemetry["provider"]
        )

        st.write(
            "Model:",
            telemetry.get("model") or "Predefined scenario"
        )

        st.metric(
            "Total tokens",
            telemetry.get("total_tokens") or 0
        )

        if telemetry["provider"] == "demo":

            st.info(
                "No LLM was invoked in demo mode."
            )

        cols = st.columns(3)

        cols[0].metric(
            "Input tokens",
            telemetry.get("input_tokens") or 0
        )

        cols[1].metric(
            "Output tokens",
            telemetry.get("output_tokens") or 0
        )

        cols[2].metric(
            "Planning duration",
            f"{telemetry['duration_seconds']:.3f}s"
        )

    st.divider()

    st.subheader("Historical live AI benchmarks")

    rows = []

    for provider in ["ollama", "databricks"]:

        report = read_json(
            f"end_to_end_{provider}.json"
        )

        if report:

            telemetry = report["ai_telemetry"]

            rows.append({
                "Provider": provider,
                "Model": telemetry["model"],
                "Tokens": telemetry["total_tokens"],
                "Planning seconds":
                    telemetry["duration_seconds"],
                "Execution seconds":
                    report["execution_seconds"],
                "Precision (%)":
                    report["evaluation"]["precision_pct"],
                "Recall (%)":
                    report["evaluation"]["recall_pct"]
            })

    if rows:

        frame = pd.DataFrame(rows)

        st.dataframe(
            frame,
            hide_index=True,
            use_container_width=True
        )

        st.plotly_chart(
            px.bar(
                frame,
                x="Provider",
                y="Planning seconds",
                color="Provider",
                title="Verified planning smoke tests"
            ),
            use_container_width=True
        )

    st.caption(
        "Historical measurements are individual runs, "
        "not generalized provider performance claims."
    )


elif page == "Execution History":

    st.subheader("Execution history and audit events")

    runs = st.session_state.execution_history
    events = st.session_state.audit_events

    a, b, c = st.columns(3)

    a.metric("Completed runs", len(runs))
    b.metric("Audit events", len(events))
    c.metric(
        "Records processed",
        f"{sum(r['records_processed'] for r in runs):,}"
    )

    st.caption(
        "History is isolated to this browser session. "
        "It is not a persistent enterprise audit store."
    )

    if runs:

        st.dataframe(
            pd.DataFrame(runs).drop(
                columns=["selected_rules"],
                errors="ignore"
            ),
            hide_index=True,
            use_container_width=True
        )

    else:
        st.info("No completed executions yet.")

    if events:

        with st.expander("Audit event details"):
            st.json(events)

    st.download_button(
        "Download audit history",
        export_audit(events, runs),
        "quality_studio_audit.json",
        "application/json"
    )


elif page == "Learn & Reproduce":

    st.subheader("Databricks AI Engineering Lab 01")

    st.markdown("""
### Learning objectives

- Generate reproducible relational synthetic data.
- Build Pydantic structured AI outputs.
- Enforce a deterministic rule allowlist.
- Implement human approval before execution.
- Execute approved quality rules.
- Compare quarantine results against ground truth.
- Measure AI token consumption and latency.

### Prerequisites

Python 3.12 and a virtual environment.

For native DQX, install Java and the locked
Databricks/Spark dependencies.

For live local AI, install Ollama and Qwen 2.5.

For Databricks AI, configure workspace authentication.
""")

    st.markdown("### Generate the insurance dataset")

    st.code(
        "python insurance_lab/generate_data.py",
        language="bash"
    )

    st.write(
        "The generator creates four business datasets, "
        "a defect manifest and a dataset summary."
    )

    generator = (
        ROOT / "insurance_lab/generate_data.py"
    )

    with st.expander("Complete synthetic data generator"):

        st.code(
            generator.read_text(),
            language="python"
        )

    st.download_button(
        "Download synthetic data generator",
        generator.read_text(),
        "generate_data.py",
        "text/x-python"
    )

    st.markdown("### Run native DQX validation")

    st.code(
        "SPARK_LOCAL_IP=127.0.0.1 "
        "python insurance_lab/run_insurance_dqx.py",
        language="bash"
    )

    st.markdown("### Run the AI-driven workflow")

    st.code(
        "AI_PROVIDER=ollama "
        "SPARK_LOCAL_IP=127.0.0.1 "
        "python -m insurance_lab.run_end_to_end",
        language="bash"
    )

    st.markdown("### Run the automated tests")

    st.code(
        "python -m pytest -q "
        "--ignore=test_databricks_models.py",
        language="bash"
    )

    st.markdown("""
### Practice exercises

1. Generate the synthetic insurance dataset.
2. Select the complete claims validation scenario.
3. Inspect and approve the three quality rules.
4. Execute the approved plan.
5. Explain why rule violations exceed quarantined rows.
6. Compare the results with the native DQX benchmark.

### Limitations

The public demo uses predefined plans, not live AI.

The Python backend implements only the ten approved
insurance rules. Parity has been verified on the
controlled synthetic dataset, not arbitrary datasets.

Approval fingerprints provide integrity checking,
not authenticated enterprise authorization.
""")

def navigate(target):

    st.session_state.workspace_page = target


workflow_pages = [
    "Overview",
    "Synthetic Data Generator",
    "AI Rule Builder",
    "Human Approval",
    "Quality Execution",
    "Quality Dashboard",
    "AI Observability",
    "Execution History",
    "Learn & Reproduce"
]

index = workflow_pages.index(page)

st.divider()

left, middle, right = st.columns([1, 2, 1])

with left:

    if index > 0:

        st.button(
            "← Back",
            on_click=navigate,
            args=(workflow_pages[index - 1],)
        )

with middle:

    st.caption(
        f"Workspace page {index + 1} "
        f"of {len(workflow_pages)}"
    )

with right:

    if index < len(workflow_pages) - 1:

        st.button(
            "Next →",
            on_click=navigate,
            args=(workflow_pages[index + 1],)
        )

st.divider()

st.caption(
    "Data Engineering Copilot | "
    "Databricks AI Engineering Labs | "
    "Independent educational project"
)
