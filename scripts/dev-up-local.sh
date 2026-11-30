#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# The base Compose file requires this variable during interpolation; the local
# override always sets the backend connection explicitly to the isolated db.
export DATABASE_URL='postgresql+psycopg2://livrusp:livrusp_local_dev@db:5432/livrusp'
# External volumes are never removed by `docker compose down -v`. Create an
# empty one on new machines; an existing volume is kept intact.
docker volume create proj-lab-eng-soft_books-dev >/dev/null
docker volume create proj-lab-eng-soft_recommender-models >/dev/null
echo 'Starting LivrUSP with an isolated local PostgreSQL database.'
echo 'The shared-server launcher remains available as ./scripts/dev-up.sh.'
exec docker compose -p livrusp-local -f infra/docker-compose.dev.yml -f infra/docker-compose.local.yml up --build "$@"
