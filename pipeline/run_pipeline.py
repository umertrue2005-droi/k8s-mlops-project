"""
Steps 4.4 - 4.6 from the command line (you can also do them in the Kubeflow UI):
  - upload the compiled pipeline YAML
  - create an Experiment
  - start a run and wait for it to finish

Prerequisite (in another terminal):
  kubectl port-forward -n kubeflow svc/ml-pipeline-ui 8080:80

Usage:
  python run_pipeline.py [--host http://localhost:8080]
"""
import argparse
import datetime as dt
import sys

import kfp

parser = argparse.ArgumentParser()
parser.add_argument("--host", default="http://localhost:8080")
parser.add_argument("--yaml", default="iris_pipeline.yaml")
parser.add_argument("--experiment", default="iris-experiment")
parser.add_argument("--no-wait", action="store_true")
args = parser.parse_args()

client = kfp.Client(host=args.host)
stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")

# 4.4 upload pipeline
pipeline = client.upload_pipeline(
    pipeline_package_path=args.yaml,
    pipeline_name=f"iris-training-pipeline-{stamp}",
    description="Iris: preprocess -> train -> evaluate -> register",
)
print(f"Uploaded pipeline id: {pipeline.pipeline_id}")

# 4.5 experiment + run
experiment = client.create_experiment(name=args.experiment)
run = client.create_run_from_pipeline_package(
    pipeline_file=args.yaml,
    arguments={},
    run_name=f"iris-run-{stamp}",
    experiment_name=args.experiment,
)
print(f"Run started: {args.host}/#/runs/details/{run.run_id}")

if args.no_wait:
    sys.exit(0)

# 4.6 monitor
result = client.wait_for_run_completion(run.run_id, timeout=1800)
state = result.state
print(f"Run finished with state: {state}")
sys.exit(0 if str(state).upper() == "SUCCEEDED" else 1)
