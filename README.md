# AI Job Tracker

[![Next.js](https://img.shields.io/badge/Next.js-16-black?logo=next.js)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker)](https://docs.docker.com/compose/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**AI-powered fullstack SaaS platform** for job tracking, resume matching, analytics, Kanban pipeline management, and interview prep — built with **Next.js**, **FastAPI**, **PostgreSQL**, and **Docker**.

> Track every application. Match roles to your resume. Move your pipeline with drag-and-drop. See conversion analytics in one dark, premium dashboard.

---

## Live demo

| Environment | URL |
|-------------|-----|
| **Web app** | _Coming soon — add your deployed URL here_ |
| **API docs** | _e.g. `https://api.yourdomain.com/docs`_ |

Replace the placeholders above after deploying (see [DEPLOYMENT.md](DEPLOYMENT.md)).

---

## Screenshots

Add captures under [`docs/screenshots/`](docs/screenshots/) and reference them here:

| Dashboard | Applications (Kanban) | Analytics |
|-----------|----------------------|-----------|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Kanban](docs/screenshots/applications-kanban.png) | ![Analytics](docs/screenshots/analytics.png) |

| Job search | Resume matching | Auth |
|------------|-----------------|----------------|
| ![Jobs](docs/screenshots/jobs-search.png) | ![Resume](docs/screenshots/resume-matching.png) | ![Login](docs/screenshots/login.png) |

> Until images are added, GitHub will show broken image links — see [What to screenshot](#what-to-screenshot) below.

---

## Features

- **Application pipeline** — Kanban board (`Saved` → `Applied` → `Interview` → `Offer` → `Rejected`) with drag-and-drop and optimistic updates
- **Job search** — Remote job discovery with save-to-pipeline (Remotive API + fallback)
- **Resume intelligence** — PDF/TXT upload, skill extraction, deterministic job match scores (no external LLM required)
- **Analytics dashboard** — KPIs, funnel, time series, stage distribution, top companies, AI insights from real data
- **Auth** — JWT registration/login, protected routes, cookie + localStorage session mirror
- **Settings & profile** — User profile, notifications UI, theme preferences
- **Production-ready ops** — Docker Compose, PostgreSQL + SQLite fallback, typed API contracts, SEO metadata

---

## Tech stack

| Layer | Technology |
|-------|------------|
| **Frontend** | Next.js 16 (App Router), TypeScript, Tailwind CSS, shadcn/ui, Recharts, @dnd-kit |
| **Backend** | FastAPI, Pydantic v2, SQLAlchemy 2, JWT (python-jose), passlib/bcrypt |
| **Database** | PostgreSQL 16 (production) · SQLite (local quick dev) |
| **Infra** | Docker, Docker Compose, optional Vercel + Railway/Render |

---

## Architecture

```mermaid
flowchart LR
  subgraph Client["Browser"]
    UI["Next.js App Router"]
  end

  subgraph FE["Frontend (Vercel / Node)"]
    API["lib/api.ts · lib/auth.ts"]
    UI --> API
  end

  subgraph BE["FastAPI Backend"]
    Routes["API Routes"]
    Services["Services Layer"]
    Repo["Repositories"]
    Routes --> Services --> Repo
  end

  subgraph DB["PostgreSQL"]
    Tables[(applications · users · resumes)]
  end

  API -->|REST + JWT| Routes
  Repo --> Tables
```

**Request flow:** UI components call the typed API layer → FastAPI validates JWT and runs business logic → SQLAlchemy reads/writes PostgreSQL (or SQLite locally).

---

## Project structure

```
ai_job_tracker_platform/
├── frontend/          # Next.js App Router UI
├── backend/           # FastAPI service
├── docs/screenshots/  # README gallery images
├── docker-compose.yml
├── .env.example
├── DEPLOYMENT.md
├── DEPLOYMENT_GUIDE.md
└── RELEASE_CHECKLIST.md
```

---

## Prerequisites

- **Node.js** 20+ and npm
- **Python** 3.12+
- **Docker** & Docker Compose (recommended)
- **Git**

---

## Quick start (Docker Compose)

```bash
git clone https://github.com/YOUR_USERNAME/ai_job_tracker_platform.git
cd ai_job_tracker_platform

# Optional: copy env template (compose has sensible defaults)
cp .env.example .env

docker compose up --build
```

| Service | URL |
|---------|-----|
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| OpenAPI docs | http://localhost:8000/docs |

Register a user at `/register`, then explore Dashboard, Applications, Jobs, Resume, and Analytics.

---

## Local development (without Docker)

### Backend (SQLite default)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env          # optional overrides
uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
cp .env.local.example .env.local
npm install
npm run dev
```

Open http://localhost:3000 — API defaults to http://localhost:8000.

### PostgreSQL locally

Set in `backend/.env`:

```env
DATABASE_URL=postgresql+psycopg://ai_user:ai_password@localhost:5432/ai_job_tracker
```

Tables are created on startup via SQLAlchemy `create_all` (no Alembic yet).

---

## Environment variables

### Root / Docker Compose (`.env.example`)

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | Postgres DSN for backend container |
| `SECRET_KEY` | JWT signing secret (**change in production**) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime (default 7 days) |
| `FRONTEND_ORIGINS` | Comma-separated CORS origins |
| `NEXT_PUBLIC_API_URL` | Browser → API URL |
| `NEXT_PUBLIC_SITE_URL` | Canonical site URL for SEO/OG |
| `API_INTERNAL_URL` | Server-side API URL inside Docker network |

### Backend (`backend/.env.example`)

See file for `PROJECT_NAME`, `ENVIRONMENT`, `DATABASE_URL`, `SECRET_KEY`, `FRONTEND_ORIGINS`.

### Frontend (`frontend/.env.local.example`)

| Variable | Description |
|----------|-------------|
| `NEXT_PUBLIC_API_URL` | Public API base URL |
| `NEXT_PUBLIC_SITE_URL` | Site URL for metadata |
| `API_INTERNAL_URL` | Optional SSR fetch URL in Docker |

**Never commit** `.env`, `.env.local`, or real secrets.

---

## Scripts

| Command | Location | Purpose |
|---------|----------|---------|
| `npm run dev` | `frontend/` | Next.js dev server |
| `npm run build` | `frontend/` | Production build |
| `uvicorn app.main:app --reload` | `backend/` | API dev server |
| `docker compose up --build` | root | Full stack |

---

## Deployment

High-level options:

- **Frontend** → [Vercel](https://vercel.com) (Next.js)
- **Backend** → [Railway](https://railway.app) or [Render](https://render.com)
- **Database** → [Neon](https://neon.tech), [Supabase](https://supabase.com), or Railway Postgres

See **[DEPLOYMENT.md](DEPLOYMENT.md)** for an overview and **[DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)** for step-by-step instructions.

---

## Roadmap

- [ ] Alembic migrations (schema versioning)
- [ ] HttpOnly cookie auth hardening
- [ ] Email verification & password reset
- [ ] Optional OpenAI enrichment for insights
- [ ] Application import (CSV / LinkedIn export)
- [ ] Team workspaces & shared pipelines
- [ ] E2E tests (Playwright) in CI
- [ ] GitHub Actions CI (lint, build, test)

---

## Future improvements

- Calendar sync for interviews (Google Calendar)
- Offer comparison & negotiation notes
- Chrome extension to save jobs from any board
- Mobile PWA offline queue for stage updates
- Role-specific analytics benchmarks

---

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a PR.

---

## License

This project is licensed under the [MIT License](LICENSE).

---

## What to screenshot

For a polished README gallery, capture **1920×1080** (or 1440×900) PNGs:

1. **dashboard.png** — `/dashboard` with stats and recent activity
2. **applications-kanban.png** — `/applications` with cards in multiple columns
3. **analytics.png** — `/analytics` with charts and period filter
4. **jobs-search.png** — `/jobs` with search results and match badges
5. **resume-matching.png** — `/resume` after uploading a sample PDF
6. **login.png** — `/login` (optional)

Save files to `docs/screenshots/` and commit.

---

## Pre-push checklist

Before your first public push, run through [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md).
