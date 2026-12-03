# Sales Insights — Instructions for Coding Agents

## Project objective
Build a small, understandable AI-native sales insights application as an independent portfolio project. An authenticated supplier user must be able to ask natural-language questions and receive answers grounded in actual sales data, restricted to that user's permitted brands.

This project starts with a locally runnable MVP and can grow with new ideas. Optimize for a working, explainable core flow, clean code, security boundaries, and straightforward local setup.

## Required stack
- Frontend: React + Vite + TypeScript.
- Backend: Python + FastAPI.
- Database: PostgreSQL.
- Local environment: Docker Compose.
- Planned AI integration: Gemini, evaluating Google ADK with narrowly scoped, backend-owned analysis tools. Implement this only when the AI milestone is explicitly requested. The chosen integration must not require a paid plan for local evaluation.

Do not add alternative frameworks, databases, authentication providers, or infrastructure without a concrete need and an explanation.

## Working method and scope control
1. Read this file and the current milestone/task before editing.
2. Implement **only the requested milestone**. Do not anticipate later features.
3. Prefer the smallest complete, testable vertical slice over speculative scaffolding.
4. Keep the application runnable after every milestone.
5. Verify changes with available tests, linters, builds, and relevant Docker checks; distinguish executed checks from checks you could not run.
6. At completion, report: changed files, what works, commands executed and their outcomes, known limitations, and the next logical milestone.
7. Do not automatically push to GitHub, create commits, or start another milestone unless specifically requested. Suggest a descriptive conventional commit message instead.
8. Preserve existing behavior when making later changes; avoid broad refactors unrelated to the task.

## Clean code principles
- Optimize for a new developer understanding the code quickly.
- Prefer explicit, descriptive names and small functions with one responsibility.
- Keep business logic outside API routes and React presentation components.
- Separate concerns: API transport, validation, business logic, persistence, and external integrations.
- Use Python type annotations and Pydantic request/response models where appropriate.
- Use TypeScript strict mode and explicit types at API boundaries; avoid `any` without justification.
- Handle errors deliberately; do not silently swallow exceptions or return misleading success states.
- Avoid duplication, dead code, unexplained magic values, unnecessary design patterns, and premature abstractions.
- Add comments for non-obvious reasoning or security decisions, not obvious syntax.
- Use consistent formatting and lightweight tooling (e.g. Ruff for Python and ESLint for TypeScript); do not set up heavyweight CI/CD for the MVP.
- Write focused tests for behavior that matters, especially authorization and analytics in later milestones.

## Repository layout
Aim for a simple structure; add folders only when there is real code to place in them:

```text
sales-insights/
├── AGENTS.md
├── README.md
├── .env.example
├── .gitignore
├── compose.yaml
├── frontend/
│   └── src/
├── backend/
│   ├── app/
│   └── tests/
└── data/
```

Suggested backend boundaries as features appear: `api/`, `core/`, `db/`, `schemas/`, `services/`, and later `ai/`. Do not create empty placeholder directories merely to match this list.

## Security and data access — non-negotiable
- Never commit real secrets, API keys, `.env`, tokens, or real customer credentials.
- Keep external LLM credentials exclusively on the backend and load them from environment variables when AI integration is added.
- The demo dataset contains five demo users but no passwords. In the auth milestone, use clearly labeled **demo-only** credentials, hash passwords with Argon2id, and never store plaintext passwords in PostgreSQL. Test passwords must never be reused in a real environment.
- Authentication and brand-level authorization are enforced **server-side for every protected request**, including all AI tool calls. Never trust a user ID or allowed brand list supplied by the browser or LLM.
- The LLM must never be given unrestricted database credentials or the ability to execute arbitrary generated SQL. Provide narrowly scoped, parameterized, read-only analytics tools instead.
- Use parameterized database access and validate inputs.
- Minimize data sent to the LLM; prefer relevant aggregates over the entire raw dataset.
- Do not invent sales results. When data is missing or a question is unsupported, return a clear, honest answer.

## Data and milestones
The supplied data contains these files: `orders.csv`, `products.csv`, `brands.csv`, `stores.csv`, `users.csv`, and `user_brand_access.csv`. Consult the dataset's `DATA.md` for column definitions **when the import milestone begins**. Do not assume column names or semantics without inspecting it.

High-level milestone order:
1. Docker + frontend/backend/database health.
2. Schema + repeatable CSV import.
3. Authentication + server-side brand authorization.
4. Gemini/ADK evaluation + grounded analytics tools + minimal query UI.
5. Dashboard polish + security/integration tests + final README.

The current Codex task determines which milestone may be implemented. No AI, authentication, CSV import, charts, or dashboard features belong in milestone 1.

## Definition of done for each milestone
- All requested acceptance criteria met, or explicit documentation of blockers.
- The app remains runnable with documented commands.
- Code is formatted, reasonably typed, and organized without needless indirection.
- Tests and relevant checks are run when possible; results are reported accurately.
- README and `.env.example` reflect any setup changes.
- No secrets are introduced into version control.
