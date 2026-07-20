# PlanPilot — Backend (FastAPI)

The PlanPilot API: JWT auth, plan generation via Google Gemini, and task
tracking. Built with FastAPI, SQLAlchemy 2, and Pydantic v2.

## Setup

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m scripts.seed            # demo user + 7 days of history (optional)
uvicorn app.main:app --reload
```

- API root: <http://localhost:8000>
- Interactive docs (Swagger): <http://localhost:8000/docs>
- Health check: <http://localhost:8000/api/health>

## Project structure

```
app/
├── main.py               # FastAPI app, CORS, router wiring, health check
├── core/
│   ├── config.py         # env-driven settings (single source of truth)
│   ├── security.py       # bcrypt + JWT helpers
│   └── deps.py           # get_db, get_current_user
├── db/
│   ├── base.py           # declarative Base + portable GUID type
│   └── session.py        # engine + SessionLocal
├── models/               # SQLAlchemy ORM models
├── schemas/              # Pydantic request/response + Gemini validation
├── prompts/              # system + user prompt builders
├── services/
│   ├── gemini_service.py # ALL Gemini calls live here (with mock fallback)
│   ├── plan_service.py   # persistence + completion scoring
│   └── auth_service.py   # register/login/refresh/logout
└── api/routes/           # thin HTTP handlers (auth, plans, tasks)
alembic/                  # migrations
scripts/seed.py           # demo data
tests/                    # pytest suite
```

## Key endpoints (Phase 1)

| Method | Path                          | Description                                  |
| ------ | ----------------------------- | -------------------------------------------- |
| POST   | `/api/auth/register`          | Create an account.                           |
| POST   | `/api/auth/login`             | Login (form fields); returns token pair.     |
| POST   | `/api/auth/refresh`           | Exchange refresh token for a new access token. |
| POST   | `/api/auth/logout`            | Revoke a refresh token.                      |
| GET    | `/api/auth/me`                | Current user (protected).                    |
| POST   | `/api/plans`                  | Generate & save a plan (`force` to replace). |
| GET    | `/api/plans/today`            | Today's plan (or null).                      |
| GET    | `/api/plans/by-date/{date}`   | Plan for a specific date.                    |
| GET    | `/api/plans/{id}`             | Plan by id.                                  |
| PATCH  | `/api/tasks/{id}/status`      | Update task status; returns updated plan.    |

## Gemini integration

All Gemini access is isolated in `services/gemini_service.py`:

- Requests **JSON-only** output using `response_mime_type: "application/json"`
  and a fixed `response_schema`.
- Validates the response with the `GeminiPlan` Pydantic model.
- On validation failure, **retries once** with a corrective instruction, then
  raises a `GeminiError` with a user-safe message.
- Wraps rate-limit / transport errors into friendly `GeminiError`s.
- Falls back to a **realistic mock plan** when `GEMINI_API_KEY` is unset, so the
  app is fully runnable without a key.

## Database

- **SQLite (default dev):** `USE_SQLITE=true`; tables auto-create on startup.
- **PostgreSQL:** set `USE_SQLITE=false` + `DATABASE_URL`, then:
  ```bash
  alembic upgrade head
  ```
- Create a new migration after model changes:
  ```bash
  alembic revision --autogenerate -m "describe change"
  ```

## Tests

```bash
pytest
```

Covers: auth flows, the Gemini service (network mocked, incl. retry logic), and
an end-to-end plan-creation + task-update integration test.
