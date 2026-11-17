# Solvigo Sales Insights — Project Plan

## Objective

Build a small, clean, AI-native sales insights application for the Solvigo developer case. An authenticated supplier user should be able to ask questions in natural language and receive accurate, data-grounded answers about **only the brands they are allowed to access**.

This is a **time-boxed MVP**, not a production deployment. Prioritize one reliable end-to-end user journey over a broad set of incomplete features.

## Constraints and technical choices

- **Frontend:** React + Vite + TypeScript
- **Backend:** Python + FastAPI
- **Database:** PostgreSQL
- **Local environment:** Docker Compose; aim for `docker compose up --build`
- **AI:** Evaluate Gemini via Google ADK first, using narrowly scoped, backend-owned analytics tools. If ADK adds unnecessary complexity, use direct Gemini function calling and document why.
- **AI credentials:** Configurable server-side API key in `.env`; never commit a real key. Aim to stay within an available free tier and do not require paid API access.
- **Data:** `orders.csv`, `products.csv`, `brands.csv`, `stores.csv`, `users.csv`, `user_brand_access.csv`; inspect `DATA.md` before defining columns and calculations.
- **Users:** The five supplied users must be able to log in. The dataset has no passwords, so provision clearly labeled demo-only credentials with password hashes stored in the database.
- **Development approach:** Five independently verifiable milestones. The repository owner handles all Git commits and pushes manually.

The developer case specifies a **private GitHub repository**, a **48-hour submission window**, and a short README explaining startup, architecture, and technical decisions. Do not continue implementation after the case window ends. The project plan intentionally does not estimate hours for individual milestones. If desired, actual time spent can be recorded separately after work is completed.

## Engineering principles

1. Follow repository-root [`AGENTS.md`](../AGENTS.md) for coding conventions and workflow.
2. Implement **one milestone at a time**. Do not add features from later milestones early.
3. Keep the codebase easy for a new developer to navigate: descriptive naming, small functions, clear module boundaries, minimal dependencies.
4. Keep HTTP endpoints thin. Separate validation, business logic, persistence, and AI orchestration as each concern becomes necessary.
5. Enforce **authentication and brand authorization in FastAPI**, including every AI tool invocation. Never trust user identity or brand permissions supplied by the LLM or client.
6. Never permit the LLM to execute arbitrary SQL or see unfiltered sales data. Database calculations must be deterministic and verifiable.
7. Keep the application runnable after each milestone. Verify completed behavior before committing.
8. Report any tests that could not be run; do not mark an acceptance criterion complete without verification.

## Progress overview

> Update these checkboxes **only after implementation and verification**. All milestones start incomplete.

- [x] **Milestone 1:** Foundation and Docker
- [x] **Milestone 2:** Database schema and CSV import
- [x] **Milestone 3:** Authentication and brand authorization
- [ ] **Milestone 4:** AI analytics and minimal query flow
- [ ] **Milestone 5:** Dashboard, verification, and final documentation

---

## Milestone 1 — Foundation and Docker

**Goal:** Start the required technology stack locally and verify communication between the browser, API, and database.

### Scope

- [x] Create a clear monorepo with `frontend/`, `backend/`, and `data/`.
- [x] Initialize React + Vite + TypeScript and Python + FastAPI.
- [x] Configure PostgreSQL and Docker Compose with a persistent database volume and healthchecks.
- [x] Add `GET /api/health` with a real database connectivity check.
- [x] Display the backend connection state on a minimal **Sales Insights** frontend page.
- [x] Add `.gitignore`, `.env.example`, and initial startup instructions in `README.md`.
- [x] Configure lightweight formatting/linting and run relevant build checks.

### Acceptance criteria

- [x] `docker compose up --build` starts the stack on a clean local setup.
- [x] The frontend loads and displays an API connectivity status based on a real request.
- [x] The health endpoint correctly reports PostgreSQL availability and failure.
- [x] No secrets or unnecessary features have been committed.

**Explicitly out of scope:** CSV imports, login, AI, analytics, and dashboard components.

---

## Milestone 2 — Database schema and CSV import

**Goal:** Load the supplied dataset into a relational model that supports correct, reproducible sales queries.

### Scope

- [x] Manually add the six original CSV files and `DATA.md` to the `data/` directory before starting implementation. Keep the original files unchanged.
- [x] Read `DATA.md` and inspect the six CSV schemas before creating models.
- [x] Implement tables, keys, and relationships for orders, products, brands, stores, users, and user-brand access.
- [x] Implement an **idempotent** import/seed command that can safely be rerun without duplicate records.
- [x] Validate references, dates, units, and any relevant sales-value fields against the source documentation.
- [x] Add a small number of deterministic SQL checks for totals and relationships.
- [x] Document how to load or reset local demo data without exposing secrets.

### Acceptance criteria

- [x] All six source files load successfully.
- [x] Re-running the import does not duplicate rows.
- [x] Row counts, relationships, and at least one sales aggregation match the source dataset.
- [x] The application still starts through Docker Compose.

**Explicitly out of scope:** Login UI, AI orchestration, and dashboard design.

---

## Milestone 3 — Authentication and brand authorization

**Goal:** Allow each dataset user to log in securely and restrict all protected data to assigned brands.

### Scope

- [x] Provision five pre-existing demo users from `users.csv` with unique, demo-only passwords.
- [x] Store **Argon2id password hashes** in PostgreSQL, never plaintext credentials.
- [x] Clearly document how reviewers can obtain the _demo-only_ login details. Do not confuse these with production credentials or API keys.
- [x] Implement login/logout and a time-limited, HttpOnly cookie-based session with appropriate local cookie/CSRF protections.
- [x] Build a minimal login page and an authenticated dashboard shell showing the current user and allowed brands.
- [x] Resolve authorized brands **server-side** from `user_brand_access.csv` for every protected data request.
- [x] Add focused tests for incorrect passwords, missing authentication, and cross-brand access attempts.

### Acceptance criteria

- [x] All five users can sign in and out using documented demo credentials.
- [x] Each user sees only their assigned brands.
- [x] A user cannot obtain another brand's data by modifying request parameters or calling an endpoint directly.
- [x] Passwords are stored hashed, and protected endpoints reject unauthenticated requests.

**Explicitly out of scope:** Registration, password reset, invitations, and production identity management.

---

## Milestone 4 — Grounded AI analytics and minimal query UI

**Goal:** Complete the core user journey: sign in, ask a natural-language question, and receive a verifiably correct answer based on authorized database data.

### Scope

- [ ] Add Gemini configuration via backend environment variables and `.env.example`, never hard-coded keys.
- [ ] Evaluate **Google ADK** with one tightly scoped tool first; only keep it if the integration remains straightforward and reliable.
- [ ] Implement `get_sales_summary` with validated parameters and deterministic, parameterized database queries.
- [ ] Enforce the authenticated user's brand permissions in the tool's backend execution path; do not accept a user ID or permissions list from the model.
- [ ] Add additional narrowly scoped tools, such as `get_top_products` and `get_sales_trend`, **only if time allows**.
- [ ] Build the simplest useful React query UI: input, submit, loading/error states, and an answer area.
- [ ] Return a clear unsupported/no-data response when the dataset cannot answer a question; never invent a number.
- [ ] Compare representative AI responses with direct SQL calculations and test forbidden-brand prompts.

### Acceptance criteria

- [ ] A logged-in user can ask at least one supported sales question in natural language.
- [ ] The model chooses a permitted analytics tool; FastAPI executes it, and the answer agrees with the database result.
- [ ] Unauthorized brand requests cannot reveal restricted figures, even through prompt manipulation.
- [ ] Free-tier errors, missing API keys, and unsupported questions fail gracefully.

**Explicitly out of scope:** Open-ended SQL generation, unrestricted database access, general-purpose agent workflows, or elaborate chat features.

---

## Milestone 5 — Dashboard, verification, and delivery

**Goal:** Turn the validated core flow into a clear, polished MVP that reviewers can run and explore independently.

### Scope

- [ ] Refine the authenticated dashboard with a clear question entry point and visible brand context.
- [ ] Add only a few high-value, **authorized** sales summary cards or simple charts; keep the AI experience central.
- [ ] Present AI answers with useful context, such as metric, period, brand, units, and underlying result where appropriate.
- [ ] Test the complete flow with different users and brand permissions.
- [ ] Test representative supported, unsupported, empty-result, and cross-brand questions.
- [ ] Verify a clean Docker startup and dataset import from a fresh environment.
- [ ] Complete `README.md`: prerequisites, one-command setup, demo logins, Gemini key configuration, architecture, AI tool design, security boundaries, limitations, and technical decision rationale.
- [ ] Update this plan to reflect only work actually completed.

### Acceptance criteria

- [ ] A reviewer can follow README instructions to start the application locally.
- [ ] The reviewer can log in as different supplied users and ask original questions, not just scripted examples.
- [ ] The displayed answers match actual authorized data, including when charted.
- [ ] Known limitations and production-vs-demo tradeoffs are documented honestly.
- [ ] The final commit contains no real credentials or API keys.

---

## Milestone review procedure

For **each** milestone:

1. Ask Codex to implement **only that milestone** and follow `AGENTS.md`.
2. Review changed files for clarity, scope, and security.
3. Run the acceptance checks; record what passed and any blockers.
4. Fix defects before marking the milestone complete.
5. The repository owner decides when and how to commit changes. **Codex must not commit or push.**
6. Continue to the next milestone only after reviewing the previous one.

## Minimum viable delivery if time runs short

**Must work:** local Docker startup, imported dataset, five logins, server-enforced brand permissions, and **one** natural-language sales question answered with database-grounded figures.

**Can be reduced or omitted:** extra AI tools, multi-turn chat, advanced charts, extra dashboard cards, additional design polish, and nonessential abstractions.

**Final review priority:** correctness and authorization first; reproducible startup second; UX polish third.
