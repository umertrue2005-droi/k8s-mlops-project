# K8s MLOps Project: Terraform → Minikube → Kubeflow → MLflow → Kubernetes + NGINX

End-to-end ML platform on a local Kubernetes cluster:

- **Terraform** provisions a Minikube cluster (control plane + node pool), namespaces, and storage
- **Kubeflow Pipelines** runs an Iris ML pipeline: preprocess → train → evaluate → package
- **MLflow** tracks runs, registers the model, and moves it **Staging → Production**
- **MLflow serving** runs as a Kubernetes **Deployment/ReplicaSet with 3–5 replicas**
- **NGINX** (Ingress controller) load-balances requests across the replicas
- **Jenkins** automates the whole flow (`Jenkinsfile`)

## Workflow

```mermaid
flowchart LR
    TF[Terraform] --> MK[Minikube cluster]
    MK --> KFP[Kubeflow Pipelines]
    J[Jenkins] -. automates .-> TF & KFP & DEP
    KFP -->|A Preprocess → B Train → C Evaluate → D Register| ML[MLflow Registry<br/>Staging → Production]
    ML --> DEP[K8s Deployment<br/>ReplicaSet x3]
    DEP --> LB[NGINX load balancer]
    LB --> U[Client / curl]
```

## Repository layout

```
.
├── infra/terraform/          # 1.x / 2.x  Terraform: providers.tf, main.tf, variables.tf, outputs.tf
├── k8s/
│   ├── kubeflow/             # 3.x  kustomize manifests for Kubeflow Pipelines 2.18.3
│   ├── mlflow/               # 5.x  MLflow tracking server + model registry
│   └── model-serving/        # 6.x / 7.x  Deployment (3 replicas), Service, PDB, NGINX Ingress
├── pipeline/                 # 4.x  KFP pipeline (iris_pipeline.py) + runner (run_pipeline.py)
├── serving/Dockerfile        # 6.1  MLflow model server image
├── scripts/                  # 7.8 / 7.9  verification + load-balancing test
└── Jenkinsfile               # automation of the whole workflow
```

## Prerequisites

| Tool | Version used | Notes |
|---|---|---|
| Docker | 24+ | Docker Desktop on Windows/macOS |
| Minikube | 1.33+ | |
| kubectl | 1.30+ | |
| Terraform | 1.5+ | |
| Python | **3.10 – 3.12** | the `kfp` SDK does not support 3.13 yet |
| RAM | 16 GB recommended | with 8–12 GB set `nodes = 1`, `memory = "7g"` |

> **Windows users:** run every command inside **WSL2 (Ubuntu)** with Docker Desktop's WSL integration turned on.

---

## Step 1 — Terraform setup

**1.1 Install Terraform** (Ubuntu / WSL):

```bash
wget -O- https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/hashicorp.list
sudo apt update && sudo apt install -y terraform
terraform -version
```

**1.2 / 1.3** The infra project is `infra/terraform/`, with `main.tf`, `variables.tf`, `providers.tf` (and `outputs.tf`).

**1.4 Init:**

```bash
cd infra/terraform
cp terraform.tfvars.example terraform.tfvars   # adjust nodes / memory for your machine
terraform init
```

## Step 2 — Provision the cluster with Terraform

- **2.1** `providers.tf` configures the **minikube** provider and the **kubernetes** provider.
- **2.2** `main.tf` creates:
  - **Network:** not needed for a local cluster; Minikube creates its own Docker network. On AWS this would be a VPC.
  - **Kubernetes cluster:** `minikube_cluster.mlops` (control plane + node pool, `nodes = 2`), with the `ingress` (NGINX), `metrics-server` and storage add-ons
  - **Storage:** `kubernetes_persistent_volume_claim.mlflow_data` for MLflow
  - Namespaces `mlflow` and `ml-serving`
- **2.3** The cluster is created through the Terraform minikube provider.
- **2.4** Plan and apply:

```bash
terraform plan
terraform apply          # type 'yes'
kubectl config use-context mlops
kubectl get nodes -o wide
cd ../..
```

## Step 3 — Install Kubeflow Pipelines on Minikube

**3.1** Installation method: Minikube + standalone Kubeflow Pipelines.

**3.2** Apply the manifests with `kubectl apply -k`:

```bash
kubectl apply -k k8s/kubeflow/cluster-scoped
kubectl wait --for condition=established --timeout=120s crd/applications.app.k8s.io
kubectl apply -k k8s/kubeflow/pipelines
```

**3.3** Wait until every pod is `Running` (this takes 5–15 minutes the first time):

```bash
kubectl get pods -n kubeflow -w
```

**3.4** Open the UI with a port-forward. Keep this terminal open:

```bash
kubectl port-forward -n kubeflow svc/ml-pipeline-ui 8080:80
```

Then browse to **http://localhost:8080**.

**Deploy MLflow** (needed by step 4's register component):

```bash
kubectl apply -k k8s/mlflow
kubectl rollout status deployment/mlflow -n mlflow
kubectl port-forward -n mlflow svc/mlflow 5000:5000     # MLflow UI -> http://localhost:5000
```

## Step 4 — ML pipeline and model training

- **4.1** Example: **Iris classification** with scikit-learn.
- **4.2** Components in `pipeline/iris_pipeline.py`:
  - **A** `preprocess_data`: load, clean, stratified train/test split
  - **B** `train_model`: StandardScaler + RandomForest, outputs the model file
  - **C** `evaluate_model`: accuracy and F1, outputs metrics
  - **D** `register_model`: packaging and registry (step 5)
- **4.3** Compile to YAML:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r pipeline/requirements.txt
cd pipeline
python iris_pipeline.py          # -> iris_pipeline.yaml
```

- **4.4 – 4.6** You can do these **in the UI** (better for the recording):
  1. Pipelines → **Upload pipeline** → pick `iris_pipeline.yaml`
  2. Experiments → **Create experiment** → `iris-experiment`
  3. **Create run** → choose the pipeline and the experiment → Start
  4. Watch the graph: A → B → C → D should all turn green

  Or **from the CLI** (with the port-forward from 3.4 still running):

```bash
python run_pipeline.py --host http://localhost:8080
cd ..
```

- **4.7 Output artifacts:** in the run, click each step → **Input/Output** to see:
  - `model`: the model file
  - `metrics`: accuracy and f1_macro (also visible under the run's **Visualizations**)
  - `train_data` / `test_data`

## Step 5 — Model packaging and registry (MLflow)

Component **D** does this automatically inside the pipeline:

- **5 / 5.1** Packages the model in MLflow format (signature + input example) and registers it as **`iris-classifier`**
- **5.2** Moves the new version **Staging → Production** and archives the older Production versions
- It only registers if accuracy ≥ `accuracy_threshold` (0.85)

To check it, open the MLflow UI → **Models → iris-classifier**. The latest version should show stage **Production**.

**Automated ML workflow:** preprocessing, training, evaluation and packaging all run as one Kubeflow pipeline. Jenkins (below) triggers it as part of CI/CD.

## Step 6 — Deploy the model with MLflow serving

**6.1** Build the MLflow model-server image *inside* Minikube, so no registry is needed:

```bash
minikube -p mlops image build -t iris-model-server:1.0 serving/
```

The container runs `mlflow models serve -m models:/iris-classifier/Production`, so it always serves the **Production** model from the registry.

## Step 7 — Kubernetes Deployment with ReplicaSet + NGINX

**7.1** Deploy with **3 replicas** (scale to 5 to show scaling):

```bash
kubectl apply -k k8s/model-serving
kubectl rollout status deployment/iris-model -n ml-serving
kubectl get deploy,rs,pods -n ml-serving -o wide

kubectl scale deployment/iris-model -n ml-serving --replicas=5   # optional demo
```

**7.8 Verify pod distribution** across nodes (spread is enforced by `topologySpreadConstraints`):

```bash
chmod +x scripts/*.sh
./scripts/verify_distribution.sh
```

**7.9 NGINX load balancing.** The Minikube `ingress` add-on is the NGINX Ingress Controller. `k8s/model-serving/ingress.yaml` routes host `iris.local` to the pods with round-robin.

```bash
# terminal 1
kubectl port-forward -n ingress-nginx svc/ingress-nginx-controller 8081:80

# terminal 2
curl -H "Host: iris.local" -H "Content-Type: application/json" \
     --data @scripts/sample_request.json http://localhost:8081/invocations
# -> {"predictions": [0, 1, 2]}

./scripts/test_load_balancing.sh http://localhost:8081 30
```

The script prints how many requests **each pod** served, which proves the load balancing.

---

## Jenkins automation

The `Jenkinsfile` runs these stages: Terraform → Kubeflow → MLflow → compile & run pipeline → build image → deploy 3 replicas → verify distribution → smoke test through NGINX.

Quick Jenkins setup (on the same machine/WSL as Minikube):

```bash
docker run -d --name jenkins --network host -u root \
  -v jenkins_home:/var/jenkins_home \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v $HOME/.kube:/root/.kube -v $HOME/.minikube:$HOME/.minikube \
  jenkins/jenkins:lts
docker exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword
```

Next, open http://localhost:8080 (stop the KFP port-forward first, or map Jenkins to another port), install the suggested plugins, and create a **Pipeline** job → *Pipeline script from SCM* → your GitHub repo URL. The agent needs `terraform`, `kubectl`, `minikube` and `python3` installed. Alternatively, install Jenkins directly in WSL with `apt`.

## Troubleshooting

| Problem | Fix |
|---|---|
| Kubeflow pods stuck in `Pending` | Not enough memory: lower `nodes` to 1 and raise `memory`, or `minikube -p mlops addons enable metrics-server` and check `kubectl top nodes` |
| `ml-pipeline` pod CrashLoopBackOff at first | Normal while MySQL starts; wait a few minutes |
| Pipeline step fails on `pip install` | The cluster needs internet; check `minikube -p mlops ssh -- curl -I https://pypi.org` |
| Register step: connection refused | MLflow not running: `kubectl get pods -n mlflow` |
| Model pods not Ready | Run the pipeline first, so a **Production** model must exist; then `kubectl rollout restart deploy/iris-model -n ml-serving` |
| `ErrImageNeverPull` / `ImagePullBackOff` | Re-run `minikube -p mlops image build -t iris-model-server:1.0 serving/` |
| `kfp` install fails | Use Python 3.10–3.12 |

## Cleanup

```bash
cd infra/terraform && terraform destroy
```

---

## Screen-recording checklist

1. Show the repo structure on GitHub
2. `terraform init` → `plan` → `apply` → `kubectl get nodes -o wide`
3. `kubectl apply -k` Kubeflow → `kubectl get pods -n kubeflow` (all Running)
4. Port-forward → Kubeflow UI
5. Compile pipeline → upload YAML in the UI → create experiment → run → all 4 steps green → open the model/metrics artifacts
6. MLflow UI → `iris-classifier` → latest version in **Production** (show the older ones Archived after a 2nd run)
7. Build image → `kubectl apply -k k8s/model-serving` → `kubectl get deploy,rs,pods -o wide`
8. `./scripts/verify_distribution.sh` (pods across nodes) → scale to 5
9. `curl` a prediction through NGINX → `./scripts/test_load_balancing.sh` (requests per pod)
10. (Optional) Jenkins job running the full pipeline
