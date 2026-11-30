#!/bin/sh
set -eu

# Existing deployments can still provide DATABASE_URL directly. Otherwise the
# production Compose stack supplies a separate PostgreSQL service and its
# credentials; encode each component because passwords may contain URL syntax.
if [ -z "${DATABASE_URL:-}" ]; then
    DATABASE_URL=$(python -c '
import os
from urllib.parse import quote
user = quote(os.environ["POSTGRES_USER"], safe="")
password = quote(os.environ["POSTGRES_PASSWORD"], safe="")
database = quote(os.environ["POSTGRES_DB"], safe="")
host = os.environ.get("POSTGRES_HOST", "db")
port = os.environ.get("POSTGRES_PORT", "5432")
print(f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{database}")
')
    export DATABASE_URL
fi

alembic upgrade head
exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
