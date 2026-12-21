#!/usr/bin/env bash
# Start the whole UrbanPulse stack (works locally and in GitHub Codespaces).
#   bash scripts/start.sh          → build + start in background, wait until healthy
#   bash scripts/start.sh --logs   → same, then follow logs
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f .env ] || cp .env.example .env

# In Codespaces the Docker daemon (docker-in-docker) may need a few seconds
for i in $(seq 1 60); do
  docker info >/dev/null 2>&1 && break
  [ "$i" -eq 1 ] && echo "Waiting for Docker daemon…"
  sleep 2
done
docker info >/dev/null 2>&1 || { echo "Docker is not available"; exit 1; }

# Codespaces: the browser opens https://<codespace>-5173.<domain>, so social sign-in must
# redirect there (unless .env already sets another public address).
if [ -n "${CODESPACE_NAME:-}" ]; then
  current=$(grep -E '^PUBLIC_BASE_URL=' .env | tail -1 | cut -d= -f2- || true)
  if [ -z "$current" ] || [[ "$current" == http://localhost* ]]; then
    export PUBLIC_BASE_URL="https://${CODESPACE_NAME}-5173.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
  fi
fi

echo "Building and starting containers (first time: a few minutes)…"
docker compose up --build -d

echo -n "Waiting for the API gateway to be healthy"
for i in $(seq 1 90); do
  status=$(docker compose ps --format '{{.Service}} {{.Health}}' 2>/dev/null | awk '$1=="gateway"{print $2}')
  [ "$status" = "healthy" ] && break
  echo -n "."; sleep 3
done
echo

docker compose ps

if [ -n "${CODESPACE_NAME:-}" ]; then
  domain="${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
  web="https://${CODESPACE_NAME}-5173.${domain}"
  api="https://${CODESPACE_NAME}-8080.${domain}/api/docs"
else
  web="http://localhost:5173"
  api="http://localhost:8080/api/docs"
fi
cat <<EOF

  UrbanPulse Bilbao is up
  ─────────────────────────────────────────────
  App (SPA):        $web
  Swagger UI:       $api
  Logs:             docker compose logs -f
  Stop:             docker compose down      (add -v to reset the database)
EOF

[ "${1:-}" = "--logs" ] && docker compose logs -f || true
