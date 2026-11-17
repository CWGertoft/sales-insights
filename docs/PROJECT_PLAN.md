# Solvigo Sales Insights — Project Plan

## Objective

Build a small, clean, AI-native sales insights application for the Solvigo developer case. An authenticated supplier user should be able to ask questions in natural language and receive accurate, data-grounded answers about **only the brands they are allowed to access**.

This is a **time-boxed MVP**, not a production deployment. Prioritize one reliable end-to-end user journey over a broad set of incomplete features.

## Constraints and technical choices

- **Frontend:** React + Vite + TypeScript
- **Backend:** Python + FastAPI
- **Database:** PostgreSQL
- **Local environment:** Docker Compose; aim for `docker compose up --build`
- **AI:** Integrate Gemini with the Google Gen AI SDK and narrowly scoped, backend-owned analytics tools. Consider Google ADK only if it clearly simplifies the initial single-tool integration.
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
- [x] **Milestone 4:** Initial Gemini integration and AI validation
- [ ] **Milestone 5:** Personalized dashboard, extended analytics, and final delivery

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

## Milestone 4 — Initial Gemini Integration and AI Validation

**Goal:** Prove that an authenticated user can ask a natural-language sales question and receive a verifiably correct answer from authorized database data.

**Prerequisite:** Milestone 3 (database import, authentication, and server-enforced brand authorization) must be implemented, tested, and approved before starting.

### Scope
- [x] Configure Gemini using backend environment variables and `.env.example`; never expose the API key to the client or commit it.
- [x] Integrate Gemini using the Google Gen AI SDK. Consider Google ADK only if it clearly simplifies the single-tool integration.
- [x] Implement one narrowly scoped function-calling tool, `get_sales_summary`, with validated dates and an optional authorized brand filter.
- [x] Compute revenue using `orders.line_total_sek` and units sold using `orders.quantity` through deterministic, parameterized database queries.
- [x] Derive the user identity from the authenticated server session and enforce `user_brand_access` in the backend. Never accept user identity or permission lists from model output.
- [x] Build a minimal React question interface with input, submit, loading/error states, and readable answer output.
- [x] Include the metric, unit (SEK or units), date range, and applied authorized brand scope in responses.
- [x] Return clear messages for unsupported questions, no data, missing API credentials, rate limits, and Gemini failures; never invent figures.
- [x] Verify tool results against independently executed SQL and test unauthorized-brand requests, including prompt manipulation.

### Initial AI validation
1. Sign in as Anna Lindqvist (Fjällkraft access).
2. Ask: "How much did my brand sell in Q2 2026?"
3. Confirm that Gemini requests `get_sales_summary`, FastAPI runs the authorized query, and the answer matches SQL.
4. Ask for a different, unauthorized brand and confirm no restricted figures are returned.
5. Repeat a supported query with a multi-brand user and verify that only their authorized brands contribute.

### Acceptance criteria
- [x] At least one natural-language sales question works end-to-end for an authenticated user.
- [x] The resulting numbers exactly match authorized database calculations.
- [x] Users with different brand permissions get appropriately scoped answers.
- [x] Prompt manipulation or tampered API requests cannot disclose unauthorized data.
- [x] Unsupported questions, empty results, missing keys, and free-tier errors fail gracefully.
- [x] No real credentials appear in client code or committed files.

**Explicitly out of scope:** Advanced dashboard widgets, additional AI tools, unrestricted SQL generation, autonomous workflows, and elaborate chat features.

**Review gate:** Completed. The repository owner tested the browser question flow and approved Milestone 4 on 2026-11-17. Milestone 5 has not started.

---

## Milestone 5 — Personalized Dashboard, Extended Analytics, and Final Delivery

**Goal:** Expand the validated AI workflow into a personalized sales analytics MVP, retaining authorization and numerical correctness while adding useful at-a-glance views and broader AI questions.

**Prerequisite:** Milestone 4 must be implemented, verified, and approved.

### 1. Shared dashboard and filters
- [ ] Show only metrics, products, and transaction-derived store figures for brands accessible to the signed-in user.
- [ ] Add synchronized filters for month, quarter, year, and custom date range; brand; product; store; and region where applicable.
- [ ] Default to the latest complete quarter represented in the supplied dataset (Q2 2026).
- [ ] Preselect the only brand for single-brand users; let multi-brand users choose one brand or all their authorized brands.
- [ ] Ensure every dashboard API endpoint checks authorization on the server, regardless of frontend filter options.
- [ ] Avoid assuming transactions exist after June 2026. Compare equivalent time spans and label incomplete years clearly.

### 2. Four summary cards
- [ ] **Total revenue:** Sum of `line_total_sek` in SEK.
- [ ] **Revenue change:** SEK amount and percentage versus the preceding equal-length period, when comparable.
- [ ] **Units sold:** Sum of `quantity`.
- [ ] **Active stores:** Count of distinct stores with recorded sales in the selected period.

All cards must honor the authenticated user's scope and current filters. Do not invent a percentage when the comparison period is empty or has zero revenue.

### 3. Charts and comparisons
- [ ] **Sales over time:** Revenue time series, aggregated appropriately for the selected interval.
- [ ] **Top five products:** Ranked by revenue, with units sold displayed.
- [ ] **Store performance:** Sortable revenue and unit totals by store.
- [ ] **Product-to-store comparison:** Select an authorized product and compare its sales across two or more stores in the same period.
- [ ] Reuse deterministic backend calculations for both charts and Gemini tools to avoid inconsistent numbers.

### 4. Extend Gemini with two scoped tools

**`compare_performance`**
- [ ] Compare products, stores, regions, authorized brands, and equivalent date periods.
- [ ] Support highest/lowest rankings and absolute/percentage changes when mathematically defined.
- [ ] Use the selected dashboard filters as defaults while allowing the user's question to override them explicitly.

**`detect_sales_insights`**
- [ ] Flag revenue changes exceeding an initial 20% threshold between equivalent periods (a configurable demo rule, not a statistical guarantee).
- [ ] Identify products or stores contributing most to increases or declines.
- [ ] Identify authorized products without recorded sales in a selected store/period as potential follow-up opportunities, not proven demand or stockouts.
- [ ] Distinguish measured observations from interpretations; do not invent causal explanations.

### 5. AI and dashboard experience
- [ ] Make the AI question interface accessible from the dashboard.
- [ ] Pass selected filters as validated context, but always recheck permissions in the backend.
- [ ] Allow natural-language questions beyond predefined cards within supported analytics tools.
- [ ] Present the metric, date range, authorized brand scope, units, and relevant explanation with each answer.
- [ ] Handle loading, errors, no-data cases, and unsupported questions cleanly.

### 6. Verification and delivery
- [ ] Verify all five demo accounts, including single-brand and multi-brand cases.
- [ ] Test month/quarter/year filtering, product and store comparisons, and cross-brand access denial.
- [ ] Cross-check dashboard cards, charts, and AI answers against independent SQL queries.
- [ ] Verify clean Docker startup, database initialization, and CSV import.
- [ ] Finish `README.md`: setup, demo accounts, Gemini configuration, architecture, tool boundaries, security, tests, limits, and technical decisions.
- [ ] Document only features actually implemented; ensure no keys or credentials are committed.

### Acceptance criteria
- [ ] Every demo user can access a useful dashboard with authorized data only.
- [ ] Filters consistently update the cards and visualizations.
- [ ] Users can compare an authorized product across stores.
- [ ] Supported AI answers and dashboard figures match database results.
- [ ] Unauthorized requests reveal no restricted results.
- [ ] An independent reviewer can run and test the application from the README.

### Priority if time is limited
1. Four cards and date/brand filters.
2. Sales trend chart.
3. Product and store comparisons.
4. `compare_performance`.
5. `detect_sales_insights` and additional polish.

Preserve the working and verified Milestone 4 AI flow throughout.

---

## Milestone Review Procedure

For **each** milestone:
1. Ask Codex to implement **only that milestone** and follow `AGENTS.md`.
2. Review changed files for scope, clarity, correctness, and security.
3. Run acceptance checks; record passes and blockers.
4. Fix defects before marking the milestone complete.
5. The repository owner decides when and how to commit changes. **Codex must not commit or push.**
6. Proceed only after the previous milestone is reviewed and approved.

## Minimum Viable Delivery if Time Runs Short

**Must work:** Clean local Docker startup, imported dataset, five demo logins, server-enforced brand permissions, and at least one accurate natural-language sales question backed by authorized database results.

**Can be reduced or omitted:** Extra AI tools, complex comparisons, anomaly detection, multi-turn chat, advanced visualizations, and nonessential UI polish.

**Final review priority:** Correctness and authorization first; reproducible startup second; UX polish third.

**Current status:** Milestone 4 is complete, live-tested, and approved by the repository owner. Milestone 5 has not started.
