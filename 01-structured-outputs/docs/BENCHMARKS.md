# Benchmark results

| Table | Input | Valid | Quarantine | Violations |
|---|---:|---:|---:|---:|
| Customers | 10000 | 9800 | 200 | 300 |
| Policies | 25000 | 24700 | 300 | 375 |
| Claims | 50000 | 49400 | 600 | 825 |
| Payments | 100000 | 99400 | 600 | 700 |
| Total | 185000 | 183300 | 1700 | 2200 |

Zero false positives and false negatives against synthetic ground truth. Native DQX results reproduced locally and in two managed notebooks.

| AI metric | Databricks baseline | Databricks final | Ollama baseline | Ollama final |
|---|---:|---:|---:|---:|
| Overall | 90% | 98% | 84% | 90% |
| Semantic | 100% | 97.5% | 87.5% | 87.5% |
| Governance | 100% | 100% | 100% | 100% |
| Unsupported | 0% | 100% | 40% | 100% |

50 cases per provider per version, 200 baseline/final evaluations. Models: databricks-qwen3-next-80b-a3b-instruct and qwen2.5:3b. Explicit supported/unsupported/ambiguous decisions improved combined accuracy from 87/100 to 94/100. Final semantic precision/recall: 100%/98.61% hosted, 97.18%/95.83% local. Median planned semantic latency 1.483s and 6.796s respectively. Different models and environments prevent a controlled speed comparison. Rejected requests may lack token telemetry. The final cases informed tuning; this is not independent validation or a comprehensive security assessment. See ../evidence/reports for machine-readable evidence.
