# Generating a realistic synthetic insurance dataset

## Data model

```mermaid
erDiagram
 CUSTOMERS ||--o{ POLICIES : owns
 POLICIES ||--o{ CLAIMS : covers
 CLAIMS ||--o{ PAYMENTS : receives
```

| Table | Rows | Columns |
|---|---:|---|
| customers | 10,000 | row_id, customer_id, customer_name, email, country |
| policies | 25,000 | row_id, policy_id, customer_id, effective_date, expiration_date, premium_amount, policy_status |
| claims | 50,000 | row_id, claim_id, policy_id, claim_date, claim_amount, claim_status |
| payments | 100,000 | row_id, payment_id, claim_id, payment_date, payment_amount, payment_status |

## Generate

From the lab directory, run `python insurance_lab/generate_data.py`. The [complete generator](../insurance_lab/generate_data.py) uses only Python standard-library modules and seed 42. It builds customers first, then policies referencing customers, claims referencing policies, and payments referencing claims. It writes four CSVs, defect_manifest.csv and dataset_summary.json under insurance_lab/data. The manifest records table, row_id, column and defect_type. All data is artificial.

| Defect | Every nth row | Count |
|---|---:|---:|
| Missing customer ID | 100 | 100 |
| Invalid email | 50 | 200 |
| Duplicate policy ID | 250 | 100 |
| Invalid policy dates | 200 | 125 |
| Unknown customer | 500 | 50 |
| Negative claim amount | 100 | 500 |
| Unknown policy | 250 | 200 |
| Invalid claim status | 400 | 125 |
| Negative payment amount | 200 | 500 |
| Unknown claim | 500 | 200 |

Expect 185,000 records and 2,100 injected defects across 1,600 distinct rows. Uniqueness checks flag both original and duplicate records, yielding 1,700 quarantined rows and 2,200 violations. These are different measures.

## Validate

Install the full environment described in the root README, configure Databricks authentication, and run `SPARK_LOCAL_IP=127.0.0.1 python insurance_lab/run_insurance_dqx.py`. Expected valid/quarantine counts: customers 9800/200; policies 24700/300; claims 49400/600; payments 99400/600. Reference key sets are distinct raw parent keys; quarantine does not cascade. The manifest and duplicate-key expansion provide ground truth.

## Databricks and Streamlit

Import either notebook and configure a writable Unity Catalog volume. The generator writes to a unique run directory. In Streamlit, choose Synthetic Data Generator and generate the dataset before selecting rules.

## Troubleshooting

Missing files: run the generator. Local Spark errors: verify Java 17 and SPARK_LOCAL_IP. Volume errors: check permissions. Serverless Parquet writes use overwrite only within the unique run directory. No production insurance data is required.
