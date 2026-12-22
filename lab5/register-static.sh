#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
read -rsp 'Static runner authentication token (glrt-...): ' TOKEN; echo
docker compose --profile runners up -d static-runner
docker compose exec -T static-runner gitlab-runner register --non-interactive \
  --url https://gitlab.lab.test --token "$TOKEN" \
  --tls-ca-file /etc/gitlab-runner/certs/gitlab.lab.test.crt \
  --executor docker --docker-image python:3.12-alpine \
  --docker-network-mode ict-lab5-platform --docker-privileged \
  --docker-volumes /cache \
  --docker-volumes "ict-lab5-runner-certs:/etc/gitlab-runner/certs:ro" \
  --docker-volumes "ict-lab5-runner-certs:/etc/docker/certs.d:ro"
docker compose restart static-runner
unset TOKEN
