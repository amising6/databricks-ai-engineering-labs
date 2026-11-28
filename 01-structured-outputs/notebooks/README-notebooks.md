# Lab 01 — Governed AI Data Quality Studio

Independent educational example using synthetic insurance data, Databricks Labs DQX, structured AI planning and manual approval.

## Run on Databricks
1. Import either notebook into a Unity Catalog-enabled workspace with compatible Spark compute and a writable volume. Managed Spark 4.2.0 was used in the reported runs.
2. Create the example schema and volume if permitted: `CREATE SCHEMA IF NOT EXISTS workspace.insurance_dq_lab` and `CREATE VOLUME IF NOT EXISTS workspace.insurance_dq_lab.synthetic_data` (SQL cells). Alternatively use an existing writable volume.
3. Run the package installation and Python restart cells. Set catalog, schema and volume widgets to your own resources.
4. Run the synthetic generator and native DQX cells in order. Each run uses a unique directory under the volume.
5. For the AI notebook, install its additional dependencies, select an available serving endpoint, review the plan, and manually paste your own reviewed fingerprint into the approval cell. Execute the approved rules. Model calls may consume credits. The optional benchmark is disabled by default.

## Generating a realistic synthetic insurance dataset
The complete generator is embedded in both notebooks. It uses Python standard library modules csv, json, random, datetime, pathlib and collections. Seed 42 produces the following four related CSV datasets. Run the generator cell after configuring the volume; no external data is required.

| Dataset | Rows | Fields | Injected defects |
|---|---:|---|---|
| customers | 10,000 | row_id, customer_id, customer_name, email, country | 100 null IDs; 200 invalid emails |
| policies | 25,000 | row_id, policy_id, customer_id, effective_date, expiration_date, premium_amount, policy_status | 100 duplicate injections; 125 invalid date ranges; 50 orphan customers |
| claims | 50,000 | row_id, claim_id, policy_id, claim_date, claim_amount, claim_status | 500 negative amounts; 200 orphan policies; 125 invalid statuses |
| payments | 100,000 | row_id, payment_id, claim_id, payment_date, payment_amount, payment_status | 500 negative amounts; 200 orphan claims |

Relationships: customers → policies → claims → payments. Each row has a synthetic row_id for exact defect matching. The generator writes four business CSVs, defect_manifest.csv and dataset_summary.json into `/Volumes/<catalog>/<schema>/<volume>/<run_id>/data`. Expected totals: 185,000 business records, 2,100 injected defects, 1,600 distinct injected rows. Uniqueness checks flag both members of duplicate pairs, yielding 1,700 quarantined rows and 2,200 rule violations. Multiple violations may occur on one row. No real customer information is used.

## Architecture
Natural language → structured decision → approved rule catalog → deterministic compiler → manual fingerprint approval → native DQX execution → valid/quarantine Parquet and quality metrics. MLflow spans correlate stages by workflow ID.

## Reported results
Both managed notebook native runs reported 185,000 input, 183,300 valid, 1,700 quarantined, 2,200 violations, 99.0811% quality and zero false positives/negatives against the synthetic manifest. Historical local AI benchmark: Databricks 45/50 baseline and 49/50 final; Ollama 42/50 baseline and 45/50 final. The same benchmark informed prompt refinement; these are not independent generalization results.

## Troubleshooting and limitations
- Use a writable volume and valid widget values; create resources only if authorized.
- Serverless rejected errorifexists writes in the tested environment; the notebooks use overwrite within unique run directories.
- Scorecard creation projects scalar fields before Spark schema inference to avoid empty-array inference failures.
- A blank or incorrect fingerprint blocks approval. Never automatically copy the plan hash into approval logic.
- Fixed rules, synthetic data and raw parent-key existence checks do not establish production security or general DQ accuracy. Fingerprints are integrity checks, not authentication. MLflow spans do not guarantee durable audit or approval identity.
- Public notebooks have cleared outputs and a manual approval placeholder; the cleaned exports have been syntax checked but not rerun on Databricks.
