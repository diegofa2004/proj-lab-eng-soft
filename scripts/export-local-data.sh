#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $# -ne 1 || -z "$1" ]]; then
  echo "Usage: ./scripts/export-local-data.sh /path/to/new-backup-directory" >&2
  exit 1
fi
backup_dir="$1"
if [[ -e "$backup_dir" ]]; then
  echo "The backup directory already exists; choose a new path." >&2
  exit 1
fi
umask 077
mkdir -m 700 -- "$backup_dir"
export DATABASE_URL='postgresql+psycopg2://livrusp:livrusp_local_dev@db:5432/livrusp'
compose=(docker compose -p livrusp-local -f infra/docker-compose.dev.yml -f infra/docker-compose.local.yml)
echo 'Exporting the local PostgreSQL database...'
"${compose[@]}" exec -T db pg_dump -U livrusp -d livrusp --format=custom --no-owner --no-privileges | cat > "$backup_dir/database.dump"
echo 'Exporting the local book files...'
"${compose[@]}" exec -T backend tar -C /app/content -czf - . | cat > "$backup_dir/books.tar.gz"
if [[ ! -s "$backup_dir/database.dump" || ! -s "$backup_dir/books.tar.gz" ]]; then
  echo 'The export is incomplete. Keep the original volumes and retry to a new directory.' >&2
  exit 1
fi
echo "Export created in $backup_dir (contains account data; keep it private)."
