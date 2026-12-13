"""
Iris classification pipeline for Kubeflow Pipelines (KFP v2).

Components (steps 4.2 and 5):
  A. preprocess_data   - load the Iris dataset, clean it, split into train/test
  B. train_model       - train a scikit-learn model, output a model file
  C. evaluate_model    - compute accuracy / F1, output metrics
  D. register_model    - package the model with MLflow, register it in the
                         MLflow Model Registry and move it Staging -> Production

Compile:   python iris_pipeline.py          (writes iris_pipeline.yaml)
"""
from kfp import compiler, dsl
from kfp.dsl import Dataset, Input, Metrics, Model, Output

BASE_IMAGE = "python:3.10-slim"
SKLEARN = "scikit-learn==1.5.2"
PANDAS = "pandas==2.2.3"
MLFLOW = "mlflow==2.16.2"


# --------------------------------------------------------------------------- A
@dsl.component(base_image=BASE_IMAGE, packages_to_install=[SKLEARN, PANDAS])
def preprocess_data(
    test_size: float,
    random_state: int,
    train_data: Output[Dataset],
    test_data: Output[Dataset],
):
    import pandas as pd
    from sklearn.datasets import load_iris
    from sklearn.model_selection import train_test_split

    iris = load_iris(as_frame=True)
    df = iris.frame.copy()
    df.columns = ["sepal_length", "sepal_width", "petal_length", "petal_width", "target"]

    # basic cleaning
    before = len(df)
    df = df.dropna().drop_duplicates()
    print(f"Rows: {before} -> {len(df)} after dropping NA/duplicates")

    train, test = train_test_split(
        df, test_size=test_size, random_state=random_state, stratify=df["target"]
    )
    train.to_csv(train_data.path, index=False)
    test.to_csv(test_data.path, index=False)
    print(f"Train: {train.shape}, Test: {test.shape}")


# --------------------------------------------------------------------------- B
@dsl.component(base_image=BASE_IMAGE, packages_to_install=[SKLEARN, PANDAS])
def train_model(
    train_data: Input[Dataset],
    n_estimators: int,
    max_depth: int,
    random_state: int,
    model: Output[Model],
):
    import joblib
    import pandas as pd
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    df = pd.read_csv(train_data.path)
    X, y = df.drop(columns=["target"]), df["target"]

    clf = Pipeline(
        [
            ("scaler", StandardScaler()),
            (
                "rf",
                RandomForestClassifier(
                    n_estimators=n_estimators,
                    max_depth=max_depth,
                    random_state=random_state,
                ),
            ),
        ]
    )
    clf.fit(X, y)
    joblib.dump(clf, model.path)

    model.metadata["framework"] = "scikit-learn"
    model.metadata["n_estimators"] = n_estimators
    model.metadata["max_depth"] = max_depth
    print(f"Model trained and saved to {model.path}")


# --------------------------------------------------------------------------- C
@dsl.component(base_image=BASE_IMAGE, packages_to_install=[SKLEARN, PANDAS])
def evaluate_model(
    test_data: Input[Dataset],
    model: Input[Model],
    metrics: Output[Metrics],
) -> float:
    import joblib
    import pandas as pd
    from sklearn.metrics import accuracy_score, classification_report, f1_score

    df = pd.read_csv(test_data.path)
    X, y = df.drop(columns=["target"]), df["target"]
    clf = joblib.load(model.path)
    preds = clf.predict(X)

    acc = float(accuracy_score(y, preds))
    f1 = float(f1_score(y, preds, average="macro"))
    metrics.log_metric("accuracy", acc)
    metrics.log_metric("f1_macro", f1)

    print(classification_report(y, preds))
    print(f"accuracy={acc:.4f}  f1_macro={f1:.4f}")
    return acc


# --------------------------------------------------------------------------- D
@dsl.component(base_image=BASE_IMAGE, packages_to_install=[SKLEARN, PANDAS, MLFLOW])
def register_model(
    model: Input[Model],
    test_data: Input[Dataset],
    accuracy: float,
    accuracy_threshold: float,
    mlflow_tracking_uri: str,
    registered_model_name: str,
    n_estimators: int,
    max_depth: int,
) -> str:
    import time

    import joblib
    import mlflow
    import mlflow.sklearn
    import pandas as pd
    from mlflow.models import infer_signature
    from mlflow.tracking import MlflowClient

    if accuracy < accuracy_threshold:
        raise ValueError(
            f"Accuracy {accuracy:.4f} is below threshold {accuracy_threshold}; not registering."
        )

    mlflow.set_tracking_uri(mlflow_tracking_uri)
    mlflow.set_experiment("iris-kubeflow")

    clf = joblib.load(model.path)
    X = pd.read_csv(test_data.path).drop(columns=["target"])
    signature = infer_signature(X, clf.predict(X))

    # 5 / 5.1: package the model in MLflow format and register it
    with mlflow.start_run(run_name="kfp-iris-training") as run:
        mlflow.log_params({"n_estimators": n_estimators, "max_depth": max_depth})
        mlflow.log_metric("accuracy", accuracy)
        mlflow.sklearn.log_model(
            sk_model=clf,
            artifact_path="model",
            signature=signature,
            input_example=X.head(3),
            registered_model_name=registered_model_name,
        )
        run_id = run.info.run_id

    client = MlflowClient()
    version = max(
        int(mv.version)
        for mv in client.search_model_versions(f"name='{registered_model_name}'")
        if mv.run_id == run_id
    )

    # wait until the version is READY
    for _ in range(30):
        mv = client.get_model_version(registered_model_name, str(version))
        if mv.status == "READY":
            break
        time.sleep(2)

    # 5.2: transition model stage  Staging -> Production
    client.transition_model_version_stage(registered_model_name, str(version), "Staging")
    print(f"{registered_model_name} v{version} -> Staging")
    client.transition_model_version_stage(
        registered_model_name, str(version), "Production", archive_existing_versions=True
    )
    print(f"{registered_model_name} v{version} -> Production (older versions archived)")

    return f"models:/{registered_model_name}/{version}"


# ------------------------------------------------------------------ pipeline
@dsl.pipeline(
    name="iris-training-pipeline",
    description="Preprocess -> Train -> Evaluate -> Package & register in MLflow (Staging -> Production)",
)
def iris_pipeline(
    test_size: float = 0.2,
    random_state: int = 42,
    n_estimators: int = 100,
    max_depth: int = 5,
    accuracy_threshold: float = 0.85,
    mlflow_tracking_uri: str = "http://mlflow.mlflow.svc.cluster.local:5000",
    registered_model_name: str = "iris-classifier",
):
    prep = preprocess_data(test_size=test_size, random_state=random_state)
    prep.set_display_name("A - Load & preprocess data")

    train = train_model(
        train_data=prep.outputs["train_data"],
        n_estimators=n_estimators,
        max_depth=max_depth,
        random_state=random_state,
    )
    train.set_display_name("B - Train model")

    evaluate = evaluate_model(
        test_data=prep.outputs["test_data"],
        model=train.outputs["model"],
    )
    evaluate.set_display_name("C - Evaluate model")

    register = register_model(
        model=train.outputs["model"],
        test_data=prep.outputs["test_data"],
        accuracy=evaluate.outputs["Output"],
        accuracy_threshold=accuracy_threshold,
        mlflow_tracking_uri=mlflow_tracking_uri,
        registered_model_name=registered_model_name,
        n_estimators=n_estimators,
        max_depth=max_depth,
    )
    register.set_display_name("D - Package & register (MLflow)")

    for task in (prep, train, evaluate, register):
        task.set_caching_options(False)


if __name__ == "__main__":
    # Step 4.3: compile the pipeline to YAML
    compiler.Compiler().compile(iris_pipeline, package_path="iris_pipeline.yaml")
    print("Compiled -> iris_pipeline.yaml")
