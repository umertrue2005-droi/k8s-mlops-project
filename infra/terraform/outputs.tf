output "cluster_name" {
  value = minikube_cluster.mlops.cluster_name
}

output "cluster_host" {
  value = minikube_cluster.mlops.host
}

output "namespaces" {
  value = [
    kubernetes_namespace.mlflow.metadata[0].name,
    kubernetes_namespace.serving.metadata[0].name,
  ]
}

output "next_step" {
  value = "Run: kubectl config use-context ${minikube_cluster.mlops.cluster_name} && kubectl get nodes"
}
