#!/usr/bin/env bash
# Start or stop the local demo: Odoo (Docker), the API in the memory profile, the seed, the
# reseller and NetSuite mocks, AdminOps, and the coding agent when erp-agent-service/.env exists.
#   bash scripts/local.sh up
#   bash scripts/local.sh down
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

export APP_PROFILE=memory

# Root .env (gitignored) - local-only overrides, e.g. FOUNDRY_ENDPOINT/FOUNDRY_API_KEY
# for BE-24. `set -a` exports every var the file defines without listing them here.
if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source <(grep -v '^#' .env | tr -d '\r')
  set +a
fi

export ERP_ADAPTER_MODE="${ERP_ADAPTER_MODE:-real}"
export CORS_ALLOWED_ORIGINS="${CORS_ALLOWED_ORIGINS:-http://localhost:5173,http://127.0.0.1:5173}"
export ODOO_WEBHOOK_SECRET="${ODOO_WEBHOOK_SECRET:-odoo-webhook-demo}"
export NETSUITE_WEBHOOK_SECRET="${NETSUITE_WEBHOOK_SECRET:-ns-webhook-demo}"
# Local-only: the ERPs this stack talks to are on localhost, which GenericErpProbe's SSRF
# guard refuses for a real deployment. Staging and production never set this.
export ERP_PROBE_ALLOW_PRIVATE_ADDRESSES="${ERP_PROBE_ALLOW_PRIVATE_ADDRESSES:-true}"
# Keycloak runs in docker-compose. The API and the UI must agree on this host, since it's
# also the issuer in the tokens the browser gets - 127.0.0.1 over "localhost" is deliberate:
# on this stack, Python's httpx tries localhost's IPv6 address first and only falls back to
# IPv4 after a ~2s timeout, on every single admin-API call (Keycloak has no IPv6 listener).
export KEYCLOAK_REALM_URL="http://127.0.0.1:8080/realms/o2c"
export KEYCLOAK_ISSUER="$KEYCLOAK_REALM_URL"
export KEYCLOAK_CLIENT_ID="o2c-portal"
export KEYCLOAK_ADMIN_CLIENT_ID="o2c-admin-api"
export KEYCLOAK_ADMIN_CLIENT_SECRET="admin-api-secret-change-me"  # matches keycloak-realm-export.json; local dev only
# erp-agent-service refuses every request without this (see its own AGENT_API_TOKEN
# check) — read it from that service's .env so the api sends the same value it does,
# rather than keeping the secret in two places that could drift apart.
if [[ -f erp-agent-service/.env ]]; then
  # `|| true`: grep finds nothing on a .env from before this line existed, and under
  # set -e that would otherwise kill this whole script right here. tr strips a \r —
  # this file gets edited on Windows. agent-api just won't accept requests until the
  # token is added; that's its own problem to report, not this script's to crash over.
  AGENT_API_TOKEN="$(grep -m1 '^AGENT_API_TOKEN=' erp-agent-service/.env 2>/dev/null | cut -d= -f2- | tr -d '\r')" || true
  [[ -n "$AGENT_API_TOKEN" ]] && export AGENT_API_TOKEN
fi

if [[ -x .venv/Scripts/python.exe ]]; then
  PY=".venv/Scripts/python.exe"
elif [[ -x .venv/bin/python ]]; then
  PY=".venv/bin/python"
else
  echo "No virtualenv. Create one with: python -m venv .venv && .venv/Scripts/python -m pip install -r requirements-dev.lock && .venv/Scripts/python -m pip install --no-deps -e .\""
  exit 1
fi
# Absolute so the agent can cd into its own directory and still find this interpreter.
if command -v cygpath >/dev/null 2>&1; then
  PY_ABS="$(cygpath -w "$ROOT/$PY")"
else
  PY_ABS="$ROOT/$PY"
fi

mkdir -p .local

# Docker Desktop or Podman, whichever actually has a working compose on PATH.
# `docker` alone is not enough: a stray docker CLI (e.g. no compose plugin, no
# daemon) must not be picked over a podman that works. Checked by capability, not by
# guessing from the environment - a WSL shell with Docker Desktop's WSL integration has
# a perfectly good `docker compose` too.
if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  COMPOSE=(docker compose)
elif command -v podman >/dev/null 2>&1 && podman compose version >/dev/null 2>&1; then
  COMPOSE=(podman compose)
else
  cat >&2 <<'EOF'
Neither `docker compose` nor `podman compose` works in this shell.
On Windows, run this from Git Bash instead, where your Docker Desktop/Podman install is
on PATH:
  "C:\Program Files\Git\bin\bash.exe" scripts/local.sh up
or scripts\local.cmd up from cmd.exe/PowerShell, which finds Git Bash for you.
EOF
  exit 1
fi

stop_bg() {
  # Git Bash's $! is not the Windows PID, so kill by command-line match instead.
  if [[ -n "${MSYSTEM:-}" ]]; then
    powershell.exe -NoProfile -Command \
      "Get-CimInstance Win32_Process | Where-Object { \$_.CommandLine -match 'uvicorn src\.api\.app|scripts\.dev_webhook_receiver|scripts\.mock_netsuite|uvicorn service\.app|service\.worker|vite|npm.*run dev' } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force -ErrorAction SilentlyContinue }" \
      >/dev/null 2>&1 || true
    rm -f .local/*.pid
    return 0
  fi
  local f pid
  for f in .local/*.pid; do
    [[ -f "$f" ]] || continue
    pid="$(cat "$f")"
    kill "$pid" 2>/dev/null || true
    rm -f "$f"
  done
}

start_bg() {
  local name="$1"
  shift
  "$@" >".local/${name}.log" 2>&1 &
  echo $! >".local/${name}.pid"
  echo "$name started (log: .local/${name}.log)"
}

wait_for() {
  local label="$1"
  local tries="${2:-60}"
  shift 2
  local i
  for i in $(seq 1 "$tries"); do
    if "$@" >/dev/null 2>&1; then
      echo "$label is up"
      return 0
    fi
    sleep 2
  done
  echo "$label did not become ready" >&2
  return 1
}

up() {
  # Built directly with the engine, not by compose: podman-compose's build-context path
  # handling is broken on Windows (it can't find the Dockerfile in the context it's given),
  # even though `podman build` itself works fine. --no-build then makes compose use the
  # image this just built instead of retrying that broken path on its own.
  "${COMPOSE[0]}" build -f Dockerfile.keycloak -t o2c/keycloak:local .
  "${COMPOSE[@]}" up -d --no-build odoo-db odoo keycloak
  wait_for "Keycloak" 120 curl -sf "$KEYCLOAK_REALM_URL/.well-known/openid-configuration"
  # First Odoo boot installs modules, which takes a few minutes.
  wait_for "Odoo" 150 curl -sf http://127.0.0.1:8069/web/login

  stop_bg
  # --http h11: this .venv's httptools build raises `AttributeError: module 'httptools'
  # has no attribute 'HttpRequestParser'` on the first real request (uvicorn's default
  # auto-detect picks it anyway) - flagged by BE-18's own session, which had to kill and
  # restart the API by hand with this flag mid-session to get a working process at all.
  start_bg api "$PY" -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000 --http h11
  wait_for "API" 60 curl -sf http://127.0.0.1:8000/livez

  # Seeds the in-memory API process, so it must run after every API start.
  "$PY" -m scripts.seed_demo

  start_bg reseller-mock "$PY" -m scripts.dev_webhook_receiver --port 8090 \
    --secret "$(cat .local/reseller-secret)"
  # seed_demo.py just wrote the NetSuite connection id it registered with the API - the
  # mock's webhook push needs it (the id is random per seed, mock_netsuite.py's own default
  # is a stale placeholder that was never this demo's real connection, see ADR-0025/0026
  # history: webhook pushes to it 401'd silently until this was wired up).
  start_bg netsuite "$PY" -m scripts.mock_netsuite --port 8075 \
    --webhook-url "http://127.0.0.1:8000/erp/webhook/$(cat .local/netsuite-connection-id)" \
    --webhook-secret "$NETSUITE_WEBHOOK_SECRET"
  if [[ -d ui/node_modules ]]; then
    VITE_KEYCLOAK_ISSUER_URL="$KEYCLOAK_REALM_URL" VITE_KEYCLOAK_CLIENT_ID="$KEYCLOAK_CLIENT_ID" \
      start_bg ui npm --prefix ui run dev -- --host 127.0.0.1 --port 5173
  else
    echo "UI dependencies are not installed. From ui/: npm install"
  fi
  if [[ -f erp-agent-service/.env ]] && "$PY" -c "import dotenv" >/dev/null 2>&1; then
    mkdir -p erp-agent-service/.local
    (cd erp-agent-service && start_bg agent-api "$PY_ABS" -m uvicorn service.app:app --host 127.0.0.1 --port 8002)
    (cd erp-agent-service && start_bg agent-worker "$PY_ABS" -m service.worker)
  elif [[ -f erp-agent-service/.env ]]; then
    echo "Agent dependencies are not installed. pip install -r erp-agent-service/requirements.lock"
  else
    echo "erp-agent-service/.env is missing. Copy erp-agent-service/.env.example to start the coding agent."
  fi

  cat <<'EOF'

Local demo is up.
  AdminOps                       http://127.0.0.1:5173
  API liveness                   http://127.0.0.1:8000/livez
  Operator GraphQL               http://127.0.0.1:8000/graphql/operator
  Keycloak                       http://localhost:8080  (admin / admin)
  Odoo                           http://localhost:8069  (admin / admin)
  Reseller mock                  http://127.0.0.1:8090/hooks
  NetSuite (SuiteTalk REST)      http://127.0.0.1:8075
  NetSuite triggers (Swagger)    http://127.0.0.1:8075/docs
  Adapter agent                  http://127.0.0.1:8002/livez

The seed prints the Odoo webhook URL above. Sign in to AdminOps as operator1 / operator1.
Data lives in the API process. Restarting `up` reseeds it.
Stop with: bash scripts/local.sh down
EOF
}

down() {
  stop_bg
  "${COMPOSE[@]}" stop
  echo "Stopped. Start again with: bash scripts/local.sh up"
}

case "${1:-}" in
  up) up ;;
  down) down ;;
  *)
    echo "usage: bash scripts/local.sh up|down" >&2
    exit 1
    ;;
esac
