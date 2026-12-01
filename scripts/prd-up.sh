#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ -z "${DATABASE_URL:-}" ]]; then
  database_host="${POSTGRES_HOST:-64.181.185.118}"
  database_port="${POSTGRES_PORT:-30432}"
  database_user="${POSTGRES_USER:-livrusp}"
  database_name="${POSTGRES_DB:-livrusp}"

  if [[ ! -t 0 ]]; then
    echo "Set DATABASE_URL when running outside an interactive terminal." >&2
    exit 1
  fi
  echo "LivrUSP connects to PostgreSQL at ${database_host}:${database_port} (database: ${database_name}, user: ${database_user})."
  read -r -p "Database password: " database_password
  if [[ -z "$database_password" ]]; then
    echo "A database password is required." >&2
    exit 1
  fi
  encoded_password="$(printf '%s' "$database_password" | python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.stdin.read(), safe=""))')"
  unset database_password
  export DATABASE_URL="postgresql+psycopg2://${database_user}:${encoded_password}@${database_host}:${database_port}/${database_name}"
fi

exec docker compose -f "${repo_dir}/infra/docker-compose.prd-local.yml" up --build "$@"
