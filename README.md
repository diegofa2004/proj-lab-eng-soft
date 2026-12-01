# LivrUSP
Book reading and publishing application for the Software Engineering Laboratory.

To run the development environment, install Docker Engine with Docker Compose
plugin 2.20 or later, or use Docker Desktop. That Compose version is required
because the root file uses `include`.

From the `proj-lab-eng-soft` root directory, run:

```bash
./scripts/dev-up.sh
```

Use this script instead of running `docker compose up` directly. It requests
the shared database password without displaying or storing it, exports the
connection only for that Compose session, and then starts the stack. To run in
the background, pass `-d`:

```bash
./scripts/dev-up.sh -d
```

The root file includes `infra/docker-compose.dev.yml`. On first startup, the
backend generates a private JWT key in the `jwt-secret-dev` Docker volume.
The first startup also downloads the local MiniLM embedding model and a
MiniLM cross-encoder reranker into the persistent `recommender-models` Docker
volume. Later starts reuse the files. Both models run locally and require no
training. The reranker uses a quantized ONNX model on AVX2 CPUs and the standard
ONNX model on other supported CPUs. Downloads run in a separate container; the
API and model services do not need PyTorch. If a model download fails, retry
the startup script and check the `recommender-model` logs; Premium text search
is unavailable until the reranker is ready.

The key survives container restarts and `docker compose down`; no local env
file or manual setup is needed. To override it, set `JWT_SECRET_KEY` in your
shell before running Compose.

| Service | Local address |
| --- | --- |
| Frontend Next.js | http://localhost:3000 |
| Backend FastAPI | http://localhost:8000 |
| API documentation | http://localhost:8000/docs |
| PostgreSQL compartilhado | 143.107.102.29:65432 |

The backend uses Python 3.14 and starts the `app` application in
`backend/app/main.py`. Dependencies are installed from
`backend/requirements.txt`; a local `.venv` is not required to run containers.
Changes in `backend/app` automatically restart the API, and the frontend runs
with `next dev`.

Compose connects the backend to the PostgreSQL compartilhado before starting the
frontend. This configuration is for local development against the shared
database.

## Local production-mode preview

To build and run the production images locally against the Oracle PostgreSQL server:

```bash
./scripts/prd-up.sh -d
```

The script connects by default to `64.181.185.118:30432`, database and user
`livrusp`. The PostgreSQL service must be reachable on that public address and
port; `postgres-service` is an internal Kubernetes hostname. The script prompts
for the database password and displays it as entered;
it does not write it to a local file. Docker retains the connection in the container environment.
Set `DATABASE_URL` beforehand for non-interactive use. The frontend uses the
standalone Next.js server and the backend runs without reload; code changes
require running the script again to rebuild. This stack uses the same local
ports and the same books, JWT and model volumes as the shared-database dev
stack, so stop that stack first with `docker compose down`. The backend runs
Alembic migrations against the configured database on startup. The books volume
contains files from the local dev stack and must correspond to the target database.
The first startup
may download recommendation models.

To follow logs or stop this stack:

```bash
docker compose -f infra/docker-compose.prd-local.yml logs -f
docker compose -f infra/docker-compose.prd-local.yml down
```

The production session cookie requires HTTPS, with browsers generally treating
`http://localhost` as a secure context; use localhost for this preview.

## Local database

To run without the shared database, start the isolated local stack instead:

```bash
./scripts/dev-up-local.sh -d
```

Omit `-d` to follow the logs. The first startup creates a separate PostgreSQL
volume, runs migrations and restores the Gutenberg catalog in the background from the reviewed
snapshot in `reports/`. It reuses EPUBs and covers from the existing
`proj-lab-eng-soft_books-dev` volume when present, copying them into the local
stack without modifying the originals. On a new machine, missing EPUBs are
downloaded from a Gutenberg mirror, which can make the first startup much
slower and requires internet access. The application starts while the catalog
is being populated. Unavailable books are retried on the next startup. Missing
covers are downloaded in the background and retried later if
the mirror is unavailable. Snapshot descriptions are initially excerpts of up
to 500 characters. The local stack attempts to retrieve complete Gutenberg
synopses in the background without overwriting subsequent manual edits. This
snapshot is not a full backup of the shared database.

Local accounts, reading progress, subscriptions and publications are separate
from the shared server and are not restored by the catalog snapshot. The local
database and EPUB files persist across normal container restarts. The model
cache is shared with the development stack to avoid downloading the models
again; embeddings are generated for the local database as needed.

To inspect or stop the local stack, use:

```bash
docker compose -p livrusp-local -f infra/docker-compose.dev.yml -f infra/docker-compose.local.yml logs -f backend
docker compose -p livrusp-local -f infra/docker-compose.dev.yml -f infra/docker-compose.local.yml down
```

These Compose commands require `DATABASE_URL` to be set for interpolation;
the launcher sets it automatically. To use them directly, run
`export DATABASE_URL=postgresql+psycopg2://livrusp:livrusp_local_dev@db:5432/livrusp`
in that terminal first. The local PostgreSQL credentials are for development
only and the database is not exposed on a host port. Use `./scripts/dev-up.sh`
to connect to the shared server as before; stop the local stack before switching
because both use ports 3000 and 8000.

## Administrator dashboard

The public sign-up always creates a reader account. To use the administrator
dashboard locally, register a separate account and explicitly promote it:

```bash
docker compose exec backend python -m app.seed --grant-admin YOUR_USERNAME
```

Sign in with that account to open `/admin`. The dashboard can search users and
books, inspect a user's comments, suspend or restore non-administrator accounts,
remove comments, and hide or restore books in the public catalog. Book removal
is reversible: it does not delete EPUB files or reading history. The API checks
administrator privileges for every action; hiding the dashboard from readers
is not the security boundary.

The development launcher asks for the shared PostgreSQL password without
echoing or storing it. The host, port, user and database are configured in
`infra/.env.dev`. The Next.js server receives `BACKEND_URL=http://backend:8000`.
Use `localhost:8000` in the browser to access the API. The backend uses
SQLAlchemy and one PostgreSQL session per request.

## Database

Alembic controls the schema. Pending migrations run automatically when the
backend starts through Docker. To generate a migration after changing a
SQLAlchemy model:

```bash
docker compose exec backend alembic revision --autogenerate -m "create books"
```

Review the generated file in `backend/alembic/versions/`. To apply migrations:

```bash
docker compose exec backend alembic upgrade head
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the new-feature skeleton, API
conventions, and pull request checklist.

To follow backend logs:

```bash
docker compose logs -f backend
```

After changing dependencies, rebuild images and renew the frontend anonymous
dependency volumes. The named PostgreSQL volume is preserved:

```bash
./scripts/dev-up.sh --renew-anon-volumes
```

To stop and remove containers while preserving database data:

```bash
docker compose down
```

The backend Dockerfile also has a `production` stage that starts the API without
automatic reload. To build and run only that image:

```bash
docker build --target production -t proj-lab-eng-soft-backend ./backend
docker run --rm -p 127.0.0.1:8000:8000 proj-lab-eng-soft-backend
```

References: [FastAPI with Docker](https://fastapi.tiangolo.com/deployment/docker/),
[Compose include](https://docs.docker.com/reference/compose-file/include/), and
[startup order](https://docs.docker.com/compose/how-tos/startup-order/).

## Production images

For ARM64 images published to GHCR and the server deployment procedure, see
[infra/DEPLOY-GHCR.md](infra/DEPLOY-GHCR.md).
