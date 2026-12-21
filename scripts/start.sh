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

# Social sign-in keys stored once as Codespaces secrets (Settings → Codespaces → Secrets).
# Secret names can't start with GITHUB_, so they use the UP_ prefix: UP_GITHUB_CLIENT_ID,
# UP_GITHUB_CLIENT_SECRET, UP_GOOGLE_CLIENT_ID, UP_GOOGLE_CLIENT_SECRET, UP_CLAUDE_CLIENT_ID,
# UP_CLAUDE_CLIENT_SECRET. Values in .env are used when no secret is set.
for p in GOOGLE GITHUB CLAUDE; do
  for k in CLIENT_ID CLIENT_SECRET; do
    v="UP_${p}_${k}"
    [ -n "${!v:-}" ] && export "${p}_${k}=${!v}"
  done
done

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
social=$(curl -s http://localhost:8080/api/auth/providers 2>/dev/null | grep -o '"name":"[^"]*"' | cut -d'"' -f4 | paste -sd, - | sed 's/,/, /g' || true)
cat <<EOF

  UrbanPulse Bilbao is up
  ─────────────────────────────────────────────
  App (SPA):        $web
  Swagger UI:       $api
  GraphQL:          ${web%/}/api/graphql
  Linked Data:      ${web%/}/api/mobility/ld/dataset?format=ttl
  Social sign-in:   ${social:-none configured (email + password only)}
  Redirect URIs to register at Google / GitHub / Claude:
     ${PUBLIC_BASE_URL:-$web}/api/auth/oauth/google/callback
     ${PUBLIC_BASE_URL:-$web}/api/auth/oauth/github/callback
     ${PUBLIC_BASE_URL:-$web}/api/auth/oauth/claude/callback
  Logs:             docker compose logs -f
  Stop:             docker compose down      (add -v to reset the database)
EOF

[ "${1:-}" = "--logs" ] && docker compose logs -f || true
