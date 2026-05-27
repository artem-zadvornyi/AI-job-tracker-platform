# AI Job Tracker — Backend

FastAPI service that powers the [Next.js frontend](../frontend). For now
it serves mock data; the response shapes already match
`frontend/types/*` exactly, so the frontend can switch from local
fixtures to live HTTP calls without changing a line of UI code.

---

## Stack

- **Python 3.11+** (tested on 3.13)
- **FastAPI** — HTTP layer, OpenAPI docs, automatic request/response validation
- **Pydantic v2** — typed schemas with camelCase aliases for frontend parity
- **pydantic-settings** — environment-driven configuration
- **uvicorn[standard]** — ASGI server

- **SQLAlchemy** — SQLite by default; PostgreSQL when `DATABASE_URL` is set
- **psycopg** — Postgres driver for Docker / production-style dev

---

## Folder structure

```
backend/
├── app/
│   ├── main.py              FastAPI app factory + middleware + router mount
│   ├── core/
│   │   ├── config.py        pydantic-settings (PROJECT_NAME, ENV, origins…)
│   │   └── cors.py          CORSMiddleware setup
│   ├── api/
│   │   ├── router.py        aggregates feature routers + /health
│   │   └── routes/
│   │       ├── dashboard.py
│   │       ├── applications.py
│   │       ├── analytics.py
│   │       └── profile.py
│   ├── schemas/
│   │   ├── base.py          CamelModel (snake_case ↔ camelCase JSON)
│   │   ├── application.py   Application + ApplicationStage
│   │   ├── dashboard.py     DashboardData + nested types
│   │   ├── analytics.py     AnalyticsData + nested types
│   │   └── user.py          UserProfile + UserPlan
│   └── services/
│       └── mock_service.py  hard-coded data mirroring frontend/data/mock/*
├── requirements.txt
├── .env.example
└── README.md
```

---

## Install

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Optional: copy the env example so config overrides are picked up automatically.

```bash
cp .env.example .env
```

---

## Run

```bash
uvicorn app.main:app --reload --port 8000
```

### Docker Compose (full stack)

From the repo root:

```bash
docker compose up --build
```

- Frontend: http://localhost:3000
- Backend: http://localhost:8000
- API docs: http://localhost:8000/docs

The API is now live on `http://localhost:8000`. Interactive docs:

- Swagger UI → http://localhost:8000/docs
- ReDoc      → http://localhost:8000/redoc
- OpenAPI    → http://localhost:8000/openapi.json

---

## Endpoints

| Method | Path             | Returns                              | Frontend type                          |
| ------ | ---------------- | ------------------------------------ | -------------------------------------- |
| GET    | `/health`        | `{ "status": "ok" }`                 | —                                      |
| GET    | `/dashboard`     | aggregated dashboard payload         | `DashboardData` (`types/dashboard.ts`) |
| GET    | `/applications`  | list of all applications             | `Application[]` (`types/application.ts`) |
| GET    | `/analytics`     | KPIs, weekly, funnel, top companies  | `AnalyticsData` (`types/analytics.ts`) |
| GET    | `/profile`       | current user profile                 | `UserProfile` (`types/user.ts`)        |

### JSON shape guarantee

Every response is built from a Pydantic model that inherits from
`CamelModel`. Field names are snake_case in Python (`applied_at`,
`recent_applications`, `experience_years`, …) and **camelCase in the
JSON** (`appliedAt`, `recentApplications`, `experienceYears`, …). Each
route uses `response_model_by_alias=True` so that's the wire format,
plus `response_model_exclude_none=True` so optional fields like
`salary?` and `tags?` are absent when null instead of being serialized
as `null`.

That means the frontend can drop the type assertion entirely and trust
the response.

---

## Configuration

All settings flow through `app/core/config.py` (loaded from environment
variables or a local `.env`):

| Variable           | Default                                              | Purpose                                          |
| ------------------ | ---------------------------------------------------- | ------------------------------------------------ |
| `PROJECT_NAME`     | `AI Job Tracker API`                                 | Title shown in `/docs` and OpenAPI metadata      |
| `API_VERSION`      | `0.1.0`                                              | Version shown in OpenAPI metadata                |
| `ENVIRONMENT`      | `development`                                        | Reserved for environment-specific behavior       |
| `FRONTEND_ORIGINS` | `http://localhost:3000,http://localhost:3001,http://frontend:3000` | Comma-separated CORS allowlist |
| `DATABASE_URL`     | `sqlite:///./ai_job_tracker.db`                      | Postgres DSN for Docker / production             |
| `SECRET_KEY`       | `dev-only-change-me`                                 | JWT signing secret                               |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `10080` (7 days)                          | Access token lifetime                            |

---

## Frontend integration

The Next.js frontend calls these endpoints through its own API layer at
`frontend/lib/api.ts`. The URL it points at is configured by
`NEXT_PUBLIC_API_URL` (defaults to `http://localhost:8000`, which is
where uvicorn listens above).

Today the frontend's service functions return mocks with a 500 ms delay.
Flipping to live calls is one line per function — uncomment the
`apiFetch(API_ENDPOINTS.dashboard)` branch and delete the mock branch.
Because the JSON contracts match the TypeScript types one-for-one, no UI
code has to change.

### End-to-end smoke test

With this backend running on port 8000, in another terminal:

```bash
cd frontend
cp .env.local.example .env.local        # ensures NEXT_PUBLIC_API_URL is set
npm run dev
```

After enabling the live branches in `frontend/lib/api.ts`, open
`http://localhost:3000/dashboard` and you'll see the same data this
service returns from `GET /dashboard`.

---

## What's next

1. **PostgreSQL + SQLAlchemy** — swap `mock_service.py` for real
   repositories backed by Postgres tables.
2. **Alembic migrations** — schema-as-code, versioned.
3. **JWT auth** — `Authorization: Bearer …` middleware; `/profile`
   reads the user out of the token.
4. **Write endpoints** — `POST /applications`, `PATCH /applications/{id}`,
   `DELETE /applications/{id}` for the kanban moves.
5. **Pagination & filtering** — once the applications list grows past
   the current 11 fixtures.
