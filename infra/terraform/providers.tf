terraform {
  required_version = ">= 1.5.0"

  required_providers {
    # Creates and manages a local Minikube cluster (control plane + node pool)
    minikube = {
      source  = "scott-the-programmer/minikube"
      version = "~> 0.8"
    }
    # Creates Kubernetes objects (namespaces, storage) inside that cluster
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.31"
    }
  }
}

provider "minikube" {
  kubernetes_version = var.kubernetes_version
}

# The Kubernetes provider talks to the cluster Terraform just created.
provider "kubernetes" {
  host                   = minikube_cluster.mlops.host
  client_certificate     = minikube_cluster.mlops.client_certificate
  client_key             = minikube_cluster.mlops.client_key
  cluster_ca_certificate = minikube_cluster.mlops.cluster_ca_certificate
}
