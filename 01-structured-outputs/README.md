# Lab 01: Governed AI data quality
Local baseline: Pydantic validates a proposed plan; an allowlist authorizes every check before deterministic execution. Synthetic customer data only. Run `python -m pip install -r requirements.txt`, `python quality_agent.py`, and `python -m pytest -q`.

The demo uses a fixed plan, not an LLM. Unique means a non-null value occurring exactly once; nulls fail. Email validation is a simplified pattern, not RFC validation. Empty datasets return NO_DATA. The local executor is illustrative, not scalable Spark or DQX execution.

Next: add a natural-language planner with ChatDatabricks, a DQX/Spark adapter, and MLflow tracing. Validate those integrations in an authorized workspace before claiming Databricks execution.
