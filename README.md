# Solvigo Sales Insights

Milestone 1 provides a local React, FastAPI, and PostgreSQL foundation with a real database health check. Sales data, login, and AI features are planned for later milestones.

## Start

Prerequisite: Docker Desktop (or Docker Engine with Compose). From the repository root:

```sh
docker compose up --build
```

Open [http://localhost:5173](http://localhost:5173) to see the **Sales Insights** page. It requests `/api/health` through Vite's development proxy and shows whether the API and database are connected. The API is also available at [http://localhost:8000/api/health](http://localhost:8000/api/health). A healthy response is `{"status":"ok","database":"connected"}`; database failure returns HTTP 503 with `{"status":"error","database":"unavailable"}`.

PostgreSQL data persists in the Compose `postgres_data` named volume. The backend waits for PostgreSQL's healthcheck before starting. Stop with `docker compose down`; this retains the volume.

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
