#!/usr/bin/env bash
# Step 7.8: show the Deployment -> ReplicaSet -> Pods and how pods are spread across nodes.
set -euo pipefail
NS=ml-serving

echo "== Nodes =="
kubectl get nodes -o wide
echo
echo "== Deployment =="
kubectl get deployment iris-model -n "$NS"
echo
echo "== ReplicaSet =="
kubectl get rs -n "$NS" -l app=iris-model
echo
echo "== Pods (with node) =="
kubectl get pods -n "$NS" -l app=iris-model -o wide
echo
echo "== Pods per node =="
kubectl get pods -n "$NS" -l app=iris-model -o jsonpath='{range .items[*]}{.spec.nodeName}{"\n"}{end}' \
  | sort | uniq -c
