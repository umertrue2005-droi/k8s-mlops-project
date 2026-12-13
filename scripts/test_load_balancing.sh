#!/usr/bin/env bash
# Step 7.9: send requests through NGINX and show that every replica receives traffic.
#
# Usage:  ./scripts/test_load_balancing.sh [URL] [N]
#   URL defaults to http://localhost:8081  (kubectl port-forward to the NGINX ingress controller)
set -euo pipefail
URL="${1:-http://localhost:8081}"
N="${2:-30}"
NS=ml-serving
DIR="$(cd "$(dirname "$0")" && pwd)"

echo "Sending $N prediction requests to $URL/invocations (Host: iris.local) ..."
for i in $(seq 1 "$N"); do
  curl -s -o /dev/null -w "%{http_code} " -H "Host: iris.local" \
       -H "Content-Type: application/json" \
       --data @"$DIR/sample_request.json" "$URL/invocations"
done
echo
echo
echo "Sample prediction:"
curl -s -H "Host: iris.local" -H "Content-Type: application/json" \
     --data @"$DIR/sample_request.json" "$URL/invocations"
echo
echo
echo "== /invocations requests handled per pod (from pod logs, last 5 min) =="
for pod in $(kubectl get pods -n "$NS" -l app=iris-model -o name); do
  count=$(kubectl logs -n "$NS" "$pod" --since=5m 2>/dev/null | grep -c "POST /invocations" || true)
  node=$(kubectl get -n "$NS" "$pod" -o jsonpath='{.spec.nodeName}')
  printf "%-45s node=%-12s requests=%s\n" "${pod#pod/}" "$node" "$count"
done
echo
echo "NGINX ingress view (upstream pod IPs):"
kubectl logs -n ingress-nginx -l app.kubernetes.io/component=controller --since=5m 2>/dev/null \
  | grep "/invocations" | grep -oE '\[ml-serving-iris-model-80\] \[\] [0-9.]+:[0-9]+' \
  | awk '{print $3}' | sort | uniq -c || true
