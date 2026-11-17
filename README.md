# Solvigo Sales Insights

Milestone 3 adds demo login and server-side brand authorization to the React, FastAPI, and PostgreSQL application. The dashboard shows the signed-in user and their assigned brands. Sales questions and Gemini belong to Milestone 4.

## Start and load data

Prerequisite: Docker Desktop (or Docker Engine with Compose). From the repository root:

```sh
docker compose up -d --build
docker compose exec backend alembic upgrade head
docker compose exec backend python -m scripts.import_data
docker compose exec backend python -m scripts.seed_demo_credentials
```

Open [http://localhost:5173](http://localhost:5173). The page checks `/api/health`, shows a login form, and displays the signed-in user's allowed brands. The first command starts the three services; the remaining commands create or update the schema, load the six original CSV files, and add demo-only password hashes. Run the migration and seed commands after updating an existing Milestone 2 database too. The import and credential seed can both be rerun without duplicating rows or replacing existing hashes.

Stop with `docker compose down`. PostgreSQL data persists in the `postgres_data` volume. To delete **all local database data**, run `docker compose down -v` and repeat the setup commands above.

## Demo-only logins

These public case passwords are unique to each synthetic user. They are for local evaluation only; never reuse them in a real environment. The credential seed stores Argon2id hashes in PostgreSQL, never these plaintext values.

| User | Email | Demo password | Allowed brand IDs |
| --- | --- | --- | --- |
| Anna Lindqvist | `anna.lindqvist@ncg.example.se` | `Demo-U01-Fjall!2026` | B01 |
| Johan Berg | `johan.berg@ncg.example.se` | `Demo-U02-Polarglans!2026` | B01, B02, B03 |
| Maria Holm | `maria.holm@helios.example.se` | `Demo-U03-Lumo!2026` | B05, B06 |
| Erik Sandell | `erik.sandell@helios.example.se` | `Demo-U04-Kastanj!2026` | B05, B06, B07 |
| Sofia Ek | `sofia.ek@ncg.example.se` | `Demo-U05-Averma!2026` | B02 |

The seed requires the CSV users to exist. It leaves existing credential hashes untouched, so it is safe to rerun after data import; it is not a password reset command.

## Security and API behavior

The browser sends login credentials to FastAPI through Vite's `/api` proxy. FastAPI verifies the Argon2id hash and issues a random session token in an eight-hour, HttpOnly, SameSite=Strict cookie scoped to `/api`. PostgreSQL stores only a SHA-256 hash of that token. A session is checked against the database on every protected request; logout deletes it. The browser receives a separate CSRF token from the authenticated API and must send it in `X-CSRF-Token` when signing out. Login and logout reject browser requests from origins other than `APP_ORIGIN`. For local HTTP, `COOKIE_SECURE=false`; set it to `true` when serving the frontend over HTTPS.

`GET /api/auth/me` returns the current user and CSRF token. `GET /api/brands` returns only assigned brands, and `GET /api/brands/{brand_id}` returns one brand only when the signed-in user has access. Both queries resolve membership in `user_brand_access` on the server for the current session; request parameters cannot set the user or access list. Missing authentication returns 401. A forbidden brand returns 404 without revealing whether it exists. `GET /api/health` remains public and checks real PostgreSQL connectivity.

This is demo authentication: credentials are intentionally published, local HTTP is supported, and there is no registration, reset, rate limiting, or production identity management. No sales data endpoint or AI integration exists yet.

## Environment

The defaults in `compose.yaml` are local-development values. Copy `.env.example` to `.env` to override them; `.env` is ignored by Git. `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD` configure the database. `APP_ORIGIN` must match the browser origin, normally `http://localhost:5173`. `COOKIE_SECURE=true` requires HTTPS. No AI API key is used in this milestone. Changing database credentials after first startup requires a local volume reset, which deletes existing data.

The original CSV files live in `data/dataset/`, mounted read-only by the backend. Milestone 2's import validates references, dates, quantities, and line totals in one transaction. Expected records: 7 brands, 98 products, 28 stores, 5 users, 10 access rows, and 5,202 order lines. Expected totals: 172,245 units and SEK 17,893,764. The import rejects source conflicts and does not duplicate records on rerun.

## Checks

```sh
docker compose config
docker compose ps
curl -i http://localhost:8000/api/health
```

From `backend/` with Python 3.12:

```sh
python3.12 -m venv .venv
./.venv/bin/python -m pip install -r requirements-dev.txt
./.venv/bin/ruff check .
./.venv/bin/ruff format --check .
./.venv/bin/python -m pytest
```

From `frontend/` with Node 24:

```sh
npm ci
npm run lint
npm run build
```

The backend tests include all five user permissions, invalid passwords, missing or expired sessions, CSRF, logout, cross-brand endpoint requests, and the Milestone 1 and 2 checks. To check the live browser flow, sign in with each account above, compare the displayed brands, sign out, and confirm the page returns to the login form. For a host-run Vite server, set `API_PROXY_TARGET=http://localhost:8000`; the default proxy target is `http://backend:8000` inside Compose.
