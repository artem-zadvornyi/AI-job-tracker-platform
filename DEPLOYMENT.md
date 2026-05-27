# Deployment overview

This document summarizes how to deploy **AI Job Tracker** to production. For detailed steps, see [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md).

## Recommended topology

| Component | Provider | Notes |
|-----------|----------|-------|
| **Frontend** | [Vercel](https://vercel.com) | Next.js 16, set root to `frontend/` |
| **Backend** | [Railway](https://railway.app) or [Render](https://render.com) | Docker or Python start command |
| **Database** | Neon, Supabase, or Railway Postgres | PostgreSQL 16+ |

## Architecture in production

```
Users → Vercel (Next.js) → HTTPS → Railway/Render (FastAPI) → PostgreSQL (cloud)
```

- Browser calls `NEXT_PUBLIC_API_URL` (your public API domain).
- Server Components in Docker used `API_INTERNAL_URL`; on Vercel, set `NEXT_PUBLIC_API_URL` only unless you add a private network.

## Environment variables (production)

### Backend

| Variable | Example |
|----------|---------|
| `DATABASE_URL` | `postgresql+psycopg://user:pass@host:5432/db` |
| `SECRET_KEY` | Long random string (32+ chars) |
| `ENVIRONMENT` | `production` |
| `FRONTEND_ORIGINS` | `https://your-app.vercel.app` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `10080` (optional) |

### Frontend (Vercel)

| Variable | Example |
|----------|---------|
| `NEXT_PUBLIC_API_URL` | `https://api.yourdomain.com` |
| `NEXT_PUBLIC_SITE_URL` | `https://your-app.vercel.app` |

## Pre-deploy checklist

- [ ] Generate a new `SECRET_KEY` (never reuse dev)
- [ ] Provision PostgreSQL and run app once to create tables
- [ ] Set CORS `FRONTEND_ORIGINS` to exact Vercel URL (no trailing slash mismatch)
- [ ] Enable HTTPS on API host
- [ ] Run `npm run build` locally
- [ ] Smoke test: register → login → create application → analytics

## Health checks

- Backend: `GET /health` or `GET /docs`
- Frontend: open `/` and `/login`

## Related docs

- [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) — step-by-step Vercel, Railway, Render, Postgres
- [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md) — first public GitHub push
