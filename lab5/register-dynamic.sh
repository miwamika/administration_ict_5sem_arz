#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if ! kind get clusters | grep -qx ict-lab5; then
  kind create cluster --name ict-lab5
fi
context=kind-ict-lab5
edge=$(docker compose ps -q edge)
test -n "$edge"
if [ -z "$(docker inspect -f '{{with index .NetworkSettings.Networks "kind"}}{{.IPAddress}}{{end}}' "$edge")" ]; then
  docker network connect kind "$edge"
fi
ip=$(docker inspect -f '{{with index .NetworkSettings.Networks "kind"}}{{.IPAddress}}{{end}}' "$edge")
test -n "$ip"
kubectl --context "$context" create namespace runners --dry-run=client -o yaml | kubectl --context "$context" apply -f -
kubectl --context "$context" -n runners create secret generic gitlab-cert --from-file=gitlab.lab.test.crt=local/certs/lab.crt --dry-run=client -o yaml | kubectl --context "$context" apply -f -
read -rsp 'Dynamic runner authentication token (glrt-...): ' TOKEN; echo
kubectl --context "$context" -n runners create secret generic runner-token --from-literal=runner-token="$TOKEN" --from-literal=runner-registration-token="" --dry-run=client -o yaml | kubectl --context "$context" apply -f -
unset TOKEN
cat > local/dynamic-values.yml <<VALUES
gitlabUrl: https://gitlab.lab.test
certsSecretName: gitlab-cert
concurrent: 2
rbac:
  create: true
runners:
  secret: runner-token
  config: |
    [[runners]]
      [runners.kubernetes]
        namespace = "runners"
        image = "python:3.12-alpine"
        [[runners.kubernetes.host_aliases]]
          ip = "$ip"
          hostnames = ["gitlab.lab.test"]
hostAliases:
  - ip: "$ip"
    hostnames:
      - gitlab.lab.test
VALUES
helm repo add gitlab https://charts.gitlab.io/ --force-update
helm upgrade --install ict-runner gitlab/gitlab-runner --kube-context "$context" --namespace runners --values local/dynamic-values.yml
kubectl --context "$context" -n runners get pods
