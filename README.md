# Solvigo Sales Insights

Milestone 2 adds a PostgreSQL schema and a repeatable import of the six supplied CSV files. The React and FastAPI health-check foundation remains available. Login and AI features are planned for later milestones.

## Start

Prerequisite: Docker Desktop (or Docker Engine with Compose). From the repository root:

```sh
docker compose up --build
```

Open [http://localhost:5173](http://localhost:5173) to see the **Sales Insights** page. It requests `/api/health` through Vite's development proxy and shows whether the API and database are connected. The API is also available at [http://localhost:8000/api/health](http://localhost:8000/api/health). A healthy response is `{"status":"ok","database":"connected"}`; database failure returns HTTP 503 with `{"status":"error","database":"unavailable"}`.

PostgreSQL data persists in the Compose `postgres_data` named volume. The backend waits for PostgreSQL's healthcheck before starting. Stop with `docker compose down`; this retains the volume.

## Load the sales dataset

The original files are in `data/dataset/`. From the repository root, after starting Compose:

```sh
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.import_data
```

The migration creates the tables; the import validates all six files and inserts their records in one transaction. It is safe to rerun the import. An existing record whose values differ from the source causes a clear error and leaves the database unchanged. The backend mounts `data/` read-only.

To verify counts, relationships, and a sales total directly in PostgreSQL:

```sh
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' <<'SQL'
SELECT 'brands' AS source, count(*) FROM brands
UNION ALL SELECT 'products', count(*) FROM products
UNION ALL SELECT 'stores', count(*) FROM stores
UNION ALL SELECT 'users', count(*) FROM users
UNION ALL SELECT 'user_brand_access', count(*) FROM user_brand_access
UNION ALL SELECT 'orders', count(*) FROM orders;
SELECT count(*) AS linked_order_lines FROM orders o
JOIN products p USING (product_id) JOIN brands b USING (brand_id)
JOIN stores s USING (store_id);
SELECT count(*) AS linked_user_brands FROM user_brand_access a
JOIN users u USING (user_id) JOIN brands b USING (brand_id);
SELECT sum(quantity) AS units, sum(line_total_sek) AS sales_sek FROM orders;
SQL
```

Expected counts are 7 brands, 98 products, 28 stores, 5 users, 10 user-brand access rows, and 5,202 order lines. Both relationship checks should equal their respective table counts. Expected sales are 172,245 units and SEK 17,893,764. Re-run the import command and these checks to confirm the counts stay the same. The API health endpoint should still return HTTP 200.

To recreate the local database from scratch, run the following from the repository root. **This deletes the Compose database volume and all its data**:

```sh
docker compose down -v
docker compose up -d --build
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.import_data
```

## Environment

The defaults in `compose.yaml` are for local development only. To override the database name, user, or password, copy `.env.example` to `.env` and edit it before startup. The `.env` file is ignored by Git. No AI key is needed for this milestone. If changing credentials after first startup, reset the local database volume with `docker compose down -v` before restarting; that deletes local database data.

## Checks

```sh
docker compose config
docker compose up --build
```

While Docker Compose is running, run the health check in a separate terminal:

```sh
curl -i http://localhost:8000/api/health
```

For backend code analysis and checks outside Docker, install Python 3.12 and create a local virtual environment from the repository root:

```sh
cd backend
python3.12 -m venv .venv
./.venv/bin/python -m pip install -r requirements-dev.txt
./.venv/bin/ruff check .
./.venv/bin/ruff format --check .
./.venv/bin/python -m pytest
```

Open the repository root in VS Code. The workspace setting selects `backend/.venv/bin/python` for Pylance; Docker's Python packages are not available to a host VS Code interpreter. If VS Code has already remembered a different interpreter, run **Python: Select Interpreter** from the Command Palette, choose `backend/.venv/bin/python`, and reload the window. The virtual environment is ignored by Git and is only for local editing and checks; Compose continues to use its own Python environment.

For frontend checks outside Docker, use Node 24:

```sh
cd frontend
npm ci
npm run lint
npm run build
```

The frontend proxy targets `http://backend:8000` inside Compose. For a host-run Vite server, set `API_PROXY_TARGET=http://localhost:8000`.
