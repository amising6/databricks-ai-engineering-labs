# Databricks AI Engineering Labs

Practical enterprise AI engineering tutorials by Amit Kumar Singh, part of [Data Engineering Copilot](https://dataengineeringcopilot.com).

## Lab 01 — Governed AI Data Quality Studio

Build a structured AI planner that selects approved quality rules, requires human review, and executes deterministic checks with Databricks Labs DQX. The public Streamlit demonstration uses predefined scenarios and a lightweight Python engine, not live AI inference.

```mermaid
flowchart LR
 A[Business request] --> B[Structured AI decision] --> C[Approved rule compiler] --> D[Human approval] --> E[DQX execution]
 E --> F[Valid records]
 E --> G[Quarantine]
 B --> H[MLflow]
 D --> H
 E --> H
```

## Quick start

Python 3.12 recommended. From the repository root:

```bash
cd 01-structured-outputs
python -m venv .venv-public
source .venv-public/bin/activate
pip install -r requirements-public.txt
streamlit run app.py
```

Generate synthetic data in the UI, select a scenario, review and approve the plan, execute and inspect the dashboard. No credentials or Java are needed for this mode.

## Full engineering environment

Use Python 3.12, Java 17, and the full dependency lock. Configure your own Databricks authentication and/or Ollama.

```bash
cd 01-structured-outputs
python -m venv .venv-full
source .venv-full/bin/activate
pip install -r requirements-studio.lock.txt
python insurance_lab/generate_data.py
ollama pull qwen2.5:3b
SPARK_LOCAL_IP=127.0.0.1 python insurance_lab/run_insurance_dqx.py
STUDIO_LOCAL_MODE=1 SPARK_LOCAL_IP=127.0.0.1 streamlit run app.py
```

For hosted inference use `databricks auth login --host YOUR_WORKSPACE_URL` and configure `DATABRICKS_CONFIG_PROFILE` for your own profile. For local MLflow, start `mlflow server --backend-store-uri sqlite:///mlflow.db --host 127.0.0.1 --port 5050` separately and set `STUDIO_MLFLOW_ENABLED=1` and `MLFLOW_TRACKING_URI=http://127.0.0.1:5050` when launching the local studio.

## Results

185,000 synthetic records, 10 rules, 183,300 valid records, 1,700 quarantined records, 2,200 violations, 99.0811% quality. Detection precision and recall were 100% on this controlled dataset. Final development regression: 83 tests passed. Final AI benchmark: Databricks 49/50, Ollama 45/50, compared with 45/50 and 42/50 at baseline.

## Reproduce and learn

- [Synthetic dataset tutorial](01-structured-outputs/docs/SYNTHETIC_DATA.md)
- [Benchmark methodology and limitations](01-structured-outputs/docs/BENCHMARKS.md)
- [Notebook guide](01-structured-outputs/notebooks/README-notebooks.md)
- [Governed AI notebook](01-structured-outputs/notebooks/01_governed_ai_data_quality.ipynb)
- [Standalone DQX notebook](01-structured-outputs/notebooks/02_insurance_dqx_demo.ipynb)
- [Deployment guide](01-structured-outputs/docs/DEPLOYMENT.md)

## Boundaries

AI selects registered rules rather than arbitrary SQL. Fingerprints verify plan integrity, not identity or tamper-proof authorization. Audit history is session-scoped. The public engine is not a general DQX replacement. The final benchmark reuses tuning cases and is not an independent holdout. This independent educational project is not an official Databricks product.
