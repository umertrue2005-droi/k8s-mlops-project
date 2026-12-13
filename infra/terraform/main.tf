# ---------------------------------------------------------------------------
# 1. Kubernetes cluster (control plane + node pool) — local Minikube
#    No VPC is needed because the cluster runs locally; Minikube creates its own
#    Docker network for the nodes.
# ---------------------------------------------------------------------------
resource "minikube_cluster" "mlops" {
  cluster_name = var.cluster_name
  driver       = var.driver
  nodes        = var.nodes
  cpus         = var.cpus
  memory       = var.memory
  disk_size    = var.disk_size

  addons = [
    "default-storageclass",
    "storage-provisioner",
    "metrics-server",
    "ingress", # NGINX ingress controller -> used for load balancing (step 7.9)
  ]
}

# ---------------------------------------------------------------------------
# 2. Namespaces for our workloads
#    (the "kubeflow" namespace is created by the Kubeflow manifests themselves)
# ---------------------------------------------------------------------------
resource "kubernetes_namespace" "mlflow" {
  metadata {
    name = "mlflow"
    labels = {
      project = "k8s-mlops"
    }
  }
}

resource "kubernetes_namespace" "serving" {
  metadata {
    name = "ml-serving"
    labels = {
      project = "k8s-mlops"
    }
  }
}

# ---------------------------------------------------------------------------
# 3. Storage — persistent volume for the MLflow tracking DB + model registry
# ---------------------------------------------------------------------------
resource "kubernetes_persistent_volume_claim" "mlflow_data" {
  metadata {
    name      = "mlflow-data"
    namespace = kubernetes_namespace.mlflow.metadata[0].name
  }

  spec {
    access_modes       = ["ReadWriteOnce"]
    storage_class_name = "standard"
    resources {
      requests = {
        storage = var.mlflow_storage_size
      }
    }
  }

  wait_until_bound = false
}
