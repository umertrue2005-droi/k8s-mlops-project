# Model server image: MLflow serving (step 6.1).
# Pulls the Production model from the MLflow Model Registry at startup.
# Versions match the training pipeline exactly so the pickled model loads cleanly.
FROM python:3.10-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MLFLOW_TRACKING_URI=http://mlflow.mlflow.svc.cluster.local:5000 \
    MODEL_URI=models:/iris-classifier/Production \
    GUNICORN_CMD_ARGS="--access-logfile -"

RUN pip install mlflow==2.16.2 scikit-learn==1.5.2 pandas==2.2.3

RUN useradd --create-home appuser
USER appuser
WORKDIR /home/appuser

EXPOSE 8080

# Endpoints:  GET /ping   (health)   POST /invocations   (predict)
CMD mlflow models serve -m "$MODEL_URI" --env-manager local --host 0.0.0.0 --port 8080 --workers 2
