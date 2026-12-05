#!/usr/bin/env bash
# Build, push, and roll api/worker + the mocks (netsuite, sap) and the ERP MCP servers
# (netsuite, sap) on Azure Container Apps (staging).
#
# Works with either Docker or Podman. The engine is auto-detected (Docker preferred, Podman
# as a fallback) and can be forced with ENGINE=docker or ENGINE=podman. The two differ in
# two places that this script handles explicitly — registry login and BuildKit secrets — so
# there is no "alias docker=podman" hack; each path uses the engine's own mechanism.
#
# ponytail: no tag arg handling beyond a timestamp default — add if you need
# rollback-by-tag later.
set -euo pipefail

ACR=o2cstagingacr0kyxkz
RG=rg-o2c-staging
TAG="${1:-$(date +%Y%m%d%H%M%S)}"
REGISTRY="$ACR.azurecr.io"

# --- Pick the container engine. Prefer Docker, fall back to Podman; override with ENGINE=.
ENGINE="${ENGINE:-}"
if [ -z "$ENGINE" ]; then
  if command -v docker >/dev/null 2>&1; then
    ENGINE=docker
  elif command -v podman >/dev/null 2>&1; then
    ENGINE=podman
  else
    echo "error: neither docker nor podman found on PATH (set ENGINE= to override)" >&2
    exit 1
  fi
fi
command -v "$ENGINE" >/dev/null 2>&1 || { echo "error: ENGINE=$ENGINE not found on PATH" >&2; exit 1; }
echo "Using container engine: $ENGINE"

# Docker needs BuildKit for `--secret` / `RUN --mount=type=secret` (older CLIs default it
# off); Podman supports both natively, so the flag is simply unset for it.
if [ "$ENGINE" = docker ]; then
  export DOCKER_BUILDKIT=1
fi

# --- Registry login.
# `az acr login --name` drives the Docker CLI, so it only works for Docker. For Podman, mint
# a short-lived ACR token and log in with the well-known ACR token user (a fixed all-zero
# GUID), passing the token on stdin so it never lands in the process table or shell history.
case "$ENGINE" in
  docker)
    az acr login --name "$ACR"
    ;;
  podman)
    az acr login --name "$ACR" --expose-token --output tsv --query accessToken \
      | podman login "$REGISTRY" \
          --username 00000000-0000-0000-0000-000000000000 --password-stdin
    ;;
  *)
    echo "error: unsupported ENGINE=$ENGINE (expected docker or podman)" >&2
    exit 1
    ;;
esac

# The corporate CA is mounted as a BuildKit secret (see Dockerfile.api for the convention).
# The same `--secret id=,src=` spelling works for both Docker buildx and Podman.
CA_SECRET=(--secret id=corporate_ca,src=.build-ca/corporate-ca-bundle.crt)

"$ENGINE" build "${CA_SECRET[@]}" -f Dockerfile.api    -t "$REGISTRY/o2c/api:$TAG"    .
"$ENGINE" build "${CA_SECRET[@]}" -f Dockerfile.worker -t "$REGISTRY/o2c/worker:$TAG" .
"$ENGINE" build                   -f Dockerfile.mocks  -t "$REGISTRY/mocks:$TAG"      .
# MCP server needs pip install (the SDK), so it needs the CA secret behind the proxy.
"$ENGINE" build "${CA_SECRET[@]}" -f Dockerfile.mcp    -t "$REGISTRY/mcp:$TAG"        .
"$ENGINE" build                   -f Dockerfile.keycloak -t "$REGISTRY/o2c/keycloak:$TAG" .

"$ENGINE" push "$REGISTRY/o2c/api:$TAG"
"$ENGINE" push "$REGISTRY/o2c/worker:$TAG"
"$ENGINE" push "$REGISTRY/mocks:$TAG"
"$ENGINE" push "$REGISTRY/mcp:$TAG"
"$ENGINE" push "$REGISTRY/o2c/keycloak:$TAG"

az containerapp update -g "$RG" -n o2c-staging-api               --image "$REGISTRY/o2c/api:$TAG"
az containerapp update -g "$RG" -n o2c-staging-worker            --image "$REGISTRY/o2c/worker:$TAG"
az containerapp update -g "$RG" -n o2c-staging-keycloak          --image "$REGISTRY/o2c/keycloak:$TAG"
az containerapp update -g "$RG" -n o2c-staging-mock-netsuite     --image "$REGISTRY/mocks:$TAG"
az containerapp update -g "$RG" -n o2c-staging-mock-sap          --image "$REGISTRY/mocks:$TAG"
az containerapp update -g "$RG" -n o2c-staging-mock-netsuite-mcp --image "$REGISTRY/mcp:$TAG"
az containerapp update -g "$RG" -n o2c-staging-mock-sap-mcp      --image "$REGISTRY/mcp:$TAG"

echo "Deployed tag $TAG"
echo "Reminder: this image ships migrations 0026-0028. Apply them against the staging DB"
echo "  (docs/deploy-azure.md step 4: az containerapp exec into the worker, then"
echo "   'python -m alembic upgrade head'); the roll above does not run migrations."
