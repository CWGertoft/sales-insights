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
- **Development approach:** Milestones 1–4, 5A, and 5B are independently verifiable. The repository owner handles all Git commits and pushes manually.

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
- [ ] **Milestone 5A:** Personalized dashboard, extended analytics, and final delivery
- [ ] **Milestone 5B:** AI business intelligence agent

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

## Milestone 5A — Personalized Dashboard, Extended Analytics, and Final Delivery

**Goal:** Expand the validated AI workflow into a personalized sales analytics MVP, retaining authorization and numerical correctness while adding useful at-a-glance views and broader AI questions.

**5A status (2026-11-17):** Dashboard analytics and the AI-first frontend redesign are implemented. The backend tests against the supplied dataset and frontend checks pass. The owner has not reviewed this milestone yet. Extended Gemini analytics, clean Docker startup verification, and final delivery remain open.

Milestone 5B expands the unchecked AI work below into a four-phase business intelligence plan. The original 5A tasks remain here for progress tracking.

**Prerequisite:** Milestone 4 must be implemented, verified, and approved.

### 1. Shared dashboard and filters
- [x] Show only metrics, products, and transaction-derived store figures for brands accessible to the signed-in user.
- [x] Add synchronized filters for month, quarter, year, and custom date range; brand; product; store; and region where applicable.
- [x] Default to the latest complete quarter represented in the supplied dataset (Q2 2026).
- [x] Preselect the only brand for single-brand users; let multi-brand users choose one brand or all their authorized brands.
- [x] Ensure every dashboard API endpoint checks authorization on the server, regardless of frontend filter options.
- [x] Avoid assuming transactions exist after June 2026. Compare equivalent time spans and label incomplete years clearly.

### 2. Four summary cards
- [x] **Total revenue:** Sum of `line_total_sek` in SEK.
- [x] **Revenue change:** SEK amount and percentage versus the preceding equal-length period, when comparable.
- [x] **Units sold:** Sum of `quantity`.
- [x] **Active stores:** Count of distinct stores with recorded sales in the selected period.

All cards must honor the authenticated user's scope and current filters. Do not invent a percentage when the comparison period is empty or has zero revenue.

### 3. Charts and comparisons
- [x] **Sales over time:** Revenue time series, aggregated appropriately for the selected interval.
- [x] **Top five products:** Ranked by revenue, with units sold displayed.
- [x] **Store performance:** Sortable revenue and unit totals by store.
- [x] **Product-to-store comparison:** Select an authorized product and compare its sales across two or more stores in the same period.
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
- [x] Make the AI question interface accessible from the dashboard.
- [ ] Pass selected filters as validated context, but always recheck permissions in the backend.
- [ ] Allow natural-language questions beyond predefined cards within supported analytics tools.
- [x] Present the metric, date range, authorized brand scope, units, and relevant explanation with each answer.
- [x] Handle loading, errors, no-data cases, and unsupported questions cleanly.

### 6. Verification and delivery
- [x] Verify all five demo accounts, including single-brand and multi-brand cases.
- [x] Test month/quarter/year filtering, product and store comparisons, and cross-brand access denial.
- [x] Cross-check dashboard cards, charts, and AI answers against independent SQL queries.
- [ ] Verify clean Docker startup, database initialization, and CSV import.
- [ ] Finish `README.md`: setup, demo accounts, Gemini configuration, architecture, tool boundaries, security, tests, limits, and technical decisions.
- [x] Document only features actually implemented; ensure no keys or credentials are committed.

### Acceptance criteria
- [x] Every demo user can access a useful dashboard with authorized data only.
- [x] Filters consistently update the cards and visualizations.
- [x] Users can compare an authorized product across stores.
- [x] Supported AI answers and dashboard figures match database results.
- [x] Unauthorized requests reveal no restricted results.
- [ ] An independent reviewer can run and test the application from the README.

### Priority if time is limited
1. Four cards and date/brand filters.
2. Sales trend chart.
3. Product and store comparisons.
4. `compare_performance`.
5. `detect_sales_insights` and additional polish.

Preserve the working and verified Milestone 4 AI flow throughout.

---

## Milestone 5B — AI Business Intelligence Agent

### Objective

Transform the existing Gemini-powered chat into a business intelligence assistant that delivers accurate, data-driven insights, interactive visualizations, performance comparisons, and actionable business recommendations.

The primary goal is to help business users move from raw sales data to meaningful insights and better-informed decisions.

Build upon the existing Milestone 5A dashboard, backend architecture, authentication, data access, and chat functionality.

Avoid unnecessary architectural changes, additional dashboard features, or unrelated UI redesigns.

---

### Milestone 5B.1 — AI Tools & Data Access

**Goal:** Extend the existing Gemini integration with structured tools for retrieving and analyzing business data.

#### Implementation

Implement or extend the following backend tools:

- [x] `get_sales_data`
   - [x] Retrieve sales data using existing database access.
   - [x] Support date ranges, brands, products, and store filters.
   - [x] Respect the authenticated user's data access permissions.
   - [x] Reuse existing analytics queries where possible.

- [x] `calculate_metrics`
   - [x] Calculate revenue, units sold, percentage changes, and growth rates.
   - [x] Support comparisons between available periods.
   - [x] Use deterministic calculations instead of AI-generated numerical estimates.
   - [x] Handle missing data and zero-value comparisons correctly.

- [x] `compare_performance`
   - [x] Compare products, stores, and time periods.
   - [x] Identify differences in recorded sales performance.
   - [x] Return structured comparison results.

- [x] `detect_anomalies`
   - [x] Identify unusual sales changes and performance deviations.
   - [x] Use transparent, deterministic detection rules.
   - [x] Avoid interpreting correlations as proven causes.

- [x] `prepare_visualization`
   - [x] Transform verified analytical results into structured chart and table data.
   - [x] Support bar, line, and pie chart configurations.
   - [x] Return data suitable for frontend rendering.

#### Technical Requirements

- [x] Integrate tools using Google GenAI SDK function calling.
- [x] Reuse existing backend services and database queries.
- [x] Define strict input and output schemas.
- [x] Validate all tool parameters.
- [x] Never allow Gemini to execute arbitrary SQL.
- [x] Ensure calculations are performed by backend logic.
- [x] Handle empty datasets, invalid filters, and tool failures.
- [x] Avoid duplicating existing analytics functionality.
- [x] Maintain compatibility with existing chat behavior.

#### Acceptance Criteria

- [x] Gemini can select and invoke the appropriate analytical tools.
- [x] All numerical results originate from verified backend calculations.
- [x] Tools respect existing filters and authorization rules.
- [x] Existing chat and dashboard functionality remain operational.
- [x] Automated tests cover key calculations and error scenarios.

**Verification (2026-11-17):** The backend suite passed 53 tests, Ruff lint and format checks passed, and the existing frontend lint, build, and 3 tests passed. Mocked Gemini calls exercised all declared tools, parameter rejection, two-call dispatch, and authorization. Dataset-backed tests checked filter totals, period changes, rankings, anomaly rules, and visualization data. Live Gemini selected the retained summary tool and all five new tools against the running Compose stack. Independent PostgreSQL queries matched Q2 2026 U02 revenue (SEK 1,154,479), units (14,803), preceding revenue (SEK 1,374,406), and top-three product revenues. Transient provider 5xx errors during live checks succeeded on retry. Chat chart/table rendering remains for 5B.2.

---

### Milestone 5B.2 — Rich Chat Responses & Dynamic Visualizations

**Goal:** Enable Gemini to display structured analytical results directly inside the existing chat interface.

#### Implementation

Add support for the following response types:

- [x] Data Tables
   - [x] Render structured analytical tables.
   - [x] Support product and store comparisons.
   - [x] Display relevant units, labels, and totals.

- [x] Bar Charts
   - [x] Compare revenue, units sold, or other supported metrics.
   - [x] Support product and store comparisons.

- [x] Line Charts
   - [x] Visualize sales trends over time.
   - [ ] Support period comparisons when sufficient data exists.

- [x] Pie Charts
   - [x] Visualize sales distribution and product mix.
   - [x] Display percentages and category labels.
   - [x] Handle excessive categories appropriately.

- [x] Mixed Responses
   - [x] Allow a single assistant response to contain:
     - [x] Explanatory text
     - [x] Structured tables
     - [x] Charts
     - [ ] Business insights

#### Technical Requirements

- [x] Reuse the existing frontend charting library if suitable.
- [x] Render charts using structured, validated JSON data.
- [x] Do not generate chart JavaScript directly from LLM output.
- [x] Preserve existing chat styling and responsive design.
- [x] Ensure visualizations work on desktop and mobile.
- [x] Support loading, empty, and error states.
- [x] Keep generated visualizations associated with their chat messages.
- [x] Preserve visualizations when chat history is restored, if persistence is supported.
- [x] Avoid unnecessary frontend dependencies.

#### Acceptance Criteria

Users can request:

- [x] "Show revenue by store as a bar chart."
- [x] "Visualize sales performance over time."
- [x] "Create a table of our top 10 products."
- [x] "Show product mix as a pie chart."

- [x] Gemini returns structured chart and table responses using actual database results.

- [x] Existing text-based conversations continue working normally.

**Verification (2026-11-17):** Backend Ruff and 63 tests passed; frontend ESLint, production build, and 9 tests passed. Dataset-backed API tests covered all five requested chart/table shapes, mixed blocks, signed follow-ups, and numerical agreement with source CSV totals. A read-only check of running PostgreSQL matched Q2 2026 U02 revenue (SEK 1,154,479) across store bars, monthly lines, product tables, product pies, and brand bars. The authenticated FastAPI endpoint returned all five shapes against PostgreSQL with Gemini tool selection mocked locally, and every total matched independent SQL. The existing dashboard and chat tests remained green. No frontend chart library was installed; the implementation reuses the dashboard SVG and CSS approach. After explicit owner approval, all five live Gemini prompts selected the expected visualizations and returned the PostgreSQL Q2 total (SEK 1,154,479). A model-generated trailing comma in end_date caused three initial failures; a narrow, tested normalization fixed them, and the failed prompts passed on rerun. A browser preview of the real chart/table components at desktop, 768 px, and 390 px showed no page-level horizontal overflow; this preview used synthetic display values, so live response rendering in the browser was not directly observed. Two-series overlaid period lines and 5B.3 business insight cards remain open.

---

### Milestone 5B.3 — AI Business Insights Engine

**Goal:** Transform analytical results into meaningful business insights and actionable recommendations.

This is the primary business-value feature of Milestone 5B.

#### Implementation

- [ ] Enable Gemini to generate structured business insights based on verified analytical results.

Each insight should contain:

- [ ] **Observation**
   - [ ] What does the data show?
   - [ ] Highlight significant changes, patterns, or differences.
   - [ ] Reference relevant metrics and comparison periods.

- [ ] **Business Impact**
   - [ ] Explain why the observation matters.
   - [ ] Identify potential risks, opportunities, or performance gaps.
   - [ ] Quantify the impact when supported by available data.

- [ ] **Possible Explanation**
   - [ ] Suggest plausible contributing factors.
   - [ ] Clearly distinguish hypotheses from verified findings.
   - [ ] Never invent unsupported explanations.

- [ ] **Recommended Action**
   - [ ] Suggest practical next steps.
   - [ ] Focus on actions relevant to business decision-making.
   - [ ] Explain what additional analysis may be necessary.

#### Core Analytical Capabilities

**Performance Analysis**
- [ ] Identify positive and negative sales trends.
- [ ] Highlight major revenue contributors.
- [ ] Compare performance across available periods.

**Product Analysis**
- [ ] Identify top-performing and underperforming products.
- [ ] Analyze changes in product mix.
- [ ] Identify products contributing to overall sales changes.

**Store Analysis**
- [ ] Compare recorded store performance.
- [ ] Identify significant performance differences.
- [ ] Highlight areas requiring further investigation.

**Business Opportunities**
- [ ] Identify potential growth opportunities.
- [ ] Detect areas with declining performance.
- [ ] Suggest where management should focus attention.

**Root Cause Investigation**
- [ ] Investigate which measurable factors contribute to an observed change.
- [ ] Break down revenue changes by product, store, or period.
- [ ] Clearly state when the available data cannot establish the underlying cause.

#### Structured Insight Responses

Support insight cards containing:

- [ ] Insight title
- [ ] Insight type
- [ ] Supporting metrics
- [ ] Observation
- [ ] Business impact
- [ ] Possible explanation
- [ ] Recommended action

Insight types may include:
- Growth Opportunity
- Performance Risk
- Sales Trend
- Store Performance Gap
- Product Opportunity

#### Reliability Requirements

- [ ] All metrics must be verified against tool results.
- [ ] Never fabricate revenue, growth rates, or business facts.
- [ ] Distinguish observations from assumptions and recommendations.
- [ ] Do not infer customer demand from recorded sales alone.
- [ ] Do not assume inventory availability without inventory data.
- [ ] Do not claim profitability without cost or margin data.
- [ ] Clearly communicate insufficient or unavailable data.
- [ ] Keep recommendations relevant to the available dataset.

#### Acceptance Criteria

Users can ask:

- [ ] "Analyze our sales performance and identify the biggest business opportunities."
- [ ] "Which products are negatively affecting our sales growth?"
- [ ] "What should our management team focus on?"
- [ ] "Why did revenue decrease in this period?"

- [ ] Gemini produces structured, evidence-based insights with supporting data and meaningful next steps.

---

### Milestone 5B.4 — Dashboard Integration, Follow-ups & Validation

> Historical draft: the approved 5B.4 task brief, “AI Conversation Intelligence, Reliability & Final Integration,” supersedes this section for implementation and acceptance. Dashboard-filter inheritance, generated follow-up suggestions, and copy/export controls below were not requested in that brief and remain deferred. See the 5B.4 section of the README for the implemented scope and verification.

**Goal:** Integrate AI insights with the existing dashboard experience and ensure reliable end-to-end behavior.

#### Implementation

**1. Dashboard Context Awareness**

- [ ] Connect the existing dashboard filter context to the AI chat.
- [ ] Support selected brand, store, product, and date range when applicable.
- [ ] Ensure Gemini understands the user's current analytical context.
- [ ] Allow explicit user requests to override dashboard filters.
- [ ] Clearly indicate which filters are applied to an analysis.
- [ ] Avoid changing dashboard state unexpectedly.

**2. Suggested Follow-up Questions**

- [ ] Generate contextual follow-up suggestions after analytical responses.

Examples:

- "Which products contributed most to this change?"
- "Compare these stores over the previous period."
- "Show this analysis as a chart."
- "What should we investigate next?"

- [ ] Follow-up actions reuse the relevant conversation context.

**3. Copy & Export**

- [ ] Allow users to copy analytical summaries.
- [ ] Support copying structured table data.
- [ ] Add CSV export for supported tables if feasible.
- [ ] Reuse existing UI components where possible.

**4. Validation & Testing**

Test complete workflows involving:

- [ ] Gemini tool selection
- [ ] Backend data retrieval
- [ ] Metric calculations
- [ ] Chart generation
- [ ] Business insight generation
- [ ] Dashboard filter context
- [ ] Follow-up questions
- [ ] Authorization and data isolation
- [ ] Error handling

- [ ] Test representative business questions against known dataset results.

- [ ] Verify that all numerical statements and visualizations match the underlying data.

**5. Performance & Stability**

- [ ] Avoid unnecessary database queries.
- [ ] Reuse existing analytics services.
- [ ] Minimize redundant Gemini tool calls.
- [ ] Handle API errors and rate limits gracefully.
- [ ] Preserve existing functionality from Milestones 1–5A.
- [ ] Keep implementation maintainable and appropriately scoped.

#### Acceptance Criteria

A user can:

- [ ] Select a brand and time period in the dashboard.
- [ ] Open the AI chat.
- [ ] Ask Gemini to analyze business performance.
- [ ] Receive verified metrics, charts, and structured insights.
- [ ] Review actionable recommendations.
- [ ] Continue the analysis through suggested follow-up questions.
- [ ] Copy the resulting analysis.

- [ ] All functionality respects the existing authentication, authorization, and data access rules.

---

### Out of Scope — Milestone 5B

The following features are intentionally excluded:

- Speech-to-text and audio transcription
- New dashboard KPI cards
- Major dashboard redesign
- Advanced predictive forecasting
- Multi-agent orchestration
- Unnecessary database migrations
- New external data integrations
- Unrelated refactoring

These features may be considered in future milestones.

---

### Milestone 5B — Definition of Done

Milestone 5B is complete when:

- [ ] Gemini can invoke structured business analytics tools.
- [ ] All numerical results use verified backend calculations.
- [ ] Chat supports dynamically generated tables.
- [ ] Chat supports bar, line, and pie charts.
- [ ] Gemini can identify meaningful business trends and anomalies.
- [ ] Gemini generates actionable, evidence-based business insights.
- [ ] Insights distinguish verified findings from hypotheses.
- [ ] Chat integrates relevant dashboard filter context.
- [ ] Users can explore insights through contextual follow-up questions.
- [ ] Users can copy analytical results.
- [ ] Authorization and data isolation are preserved.
- [ ] Relevant automated tests pass.
- [ ] Existing dashboard and chat functionality remain stable.

### Final Demonstration Scenario

The user asks:

"Analyze our sales performance, identify the three biggest business opportunities, and show supporting charts."

Expected result:

1. Gemini identifies and invokes the required analytical tools.
2. The backend retrieves and calculates relevant business metrics.
3. Gemini identifies data-supported trends, risks, and opportunities.
4. The chat displays relevant charts and structured insights.
5. Each insight includes supporting evidence and recommended next steps.
6. Gemini suggests relevant follow-up questions.

**Success criterion:** The application demonstrates a complete workflow from business data to decision-support insights, not merely a conversational AI interface.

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

**Current status (2026-11-18):** The 5B.3 implementation is merged into `main`. The approved 5B.4 conversation-intelligence brief is implemented on `feature/5b4-conversation-reliability` and verified with automated tests, PostgreSQL checks, live Gemini questions and follow-ups, company-isolation checks, and a responsive browser review. Owner review remains the final delivery step. The older dashboard-context and copy/export backlog above remains deferred.
