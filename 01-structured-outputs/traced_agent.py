import json
import sys
import mlflow
from governed_agent import run_agent
import governed_agent as agent

agent.validate_request = mlflow.trace(name="Request Authorization", span_type="CHAIN")(agent.validate_request)
agent.generate_plan = mlflow.trace(name="LLM Planning", span_type="LLM")(agent.generate_plan)
agent.normalize_plan = mlflow.trace(name="Plan Normalization", span_type="CHAIN")(agent.normalize_plan)
agent.execute = mlflow.trace(name="Data Quality Execution", span_type="TOOL")(agent.execute)

mlflow.set_tracking_uri("http://127.0.0.1:5050")
mlflow.set_experiment("Governed-AI-Data-Quality-Agent")

@mlflow.trace(name="Governed DQ Agent", span_type="AGENT")
def traced_run(question):
    return run_agent(question)

if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Check customer IDs for duplicates and missing values"
    print(json.dumps(traced_run(question), indent=2))
