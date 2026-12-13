variable "cluster_name" {
  description = "Minikube profile / cluster name"
  type        = string
  default     = "mlops"
}

variable "kubernetes_version" {
  description = "Kubernetes version for the cluster"
  type        = string
  default     = "v1.30.0"
}

variable "driver" {
  description = "Minikube driver (docker works on Linux, macOS and Windows/WSL2)"
  type        = string
  default     = "docker"
}

variable "nodes" {
  description = "Number of nodes (1 control plane + workers). 2+ lets us show pod distribution across nodes."
  type        = number
  default     = 2
}

variable "cpus" {
  description = "CPUs per node"
  type        = number
  default     = 4
}

variable "memory" {
  description = "Memory per node (e.g. 6g). Kubeflow Pipelines needs roughly 6 GB in total."
  type        = string
  default     = "6g"
}

variable "disk_size" {
  description = "Disk size per node"
  type        = string
  default     = "30g"
}

variable "mlflow_storage_size" {
  description = "Size of the persistent volume used by MLflow (DB + model artifacts)"
  type        = string
  default     = "5Gi"
}
