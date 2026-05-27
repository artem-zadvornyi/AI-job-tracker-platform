# Deployment guide

Step-by-step instructions for deploying AI Job Tracker: **Vercel** (frontend), **Railway or Render** (backend), and **cloud PostgreSQL**.

---

## 1. PostgreSQL (database)

Choose one provider and create a database.

### Option A: Neon

1. Create a project at [neon.tech](https://neon.tech).
2. Copy the connection string (PostgreSQL).
3. Convert for SQLAlchemy if needed:
   ```text
   postgresql+psycopg://USER:PASSWORD@HOST/DBNAME?sslmode=require
   ```

### Option B: Supabase

1. New project → **Settings → Database** → connection string (URI).
2. Use the **Session** or **Transaction** pooler URL for server apps; append `postgresql+psycopg://` driver prefix for this backend.

### Option C: Railway Postgres

1. Add **PostgreSQL** plugin to your Railway project.
2. Reference `${{Postgres.DATABASE_URL}}` in the backend service (Railway often provides `postgres://` — replace scheme with `postgresql+psycopg://` if required).

**Note:** The app runs `create_all` on startup. For production at scale, plan Alembic migrations later.

---

## 2. Backend (FastAPI)

### Railway

1. New project → **Deploy from GitHub** → select this repo.
2. Set **root directory** to `backend` (or deploy via `backend/Dockerfile`).
3. **Start command** (if not using Dockerfile):
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port $PORT
   ```
4. **Variables:**

   | Key | Value |
   |-----|-------|
   | `DATABASE_URL` | Your Postgres DSN |
   | `SECRET_KEY` | `openssl rand -hex 32` |
   | `ENVIRONMENT` | `production` |
   | `FRONTEND_ORIGINS` | `https://YOUR-APP.vercel.app` |
   | `ACCESS_TOKEN_EXPIRE_MINUTES` | `10080` |

5. Generate a public domain (e.g. `https://ai-job-tracker-api.up.railway.app`).
6. Verify: `https://YOUR-API/docs`

### Render

1. **New → Web Service** → connect repo.
2. **Root directory:** `backend`
3. **Runtime:** Docker **or** Python
4. **Build command:** `pip install -r requirements.txt`
5. **Start command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
6. Add the same environment variables as Railway.
7. **Health check path:** `/docs` or `/openapi.json`

### Docker image (either platform)

Build from `backend/Dockerfile`:

```bash
docker build -t ai-job-tracker-api ./backend
docker run -p 8000:8000 \
  -e DATABASE_URL="postgresql+psycopg://..." \
  -e SECRET_KEY="..." \
  -e FRONTEND_ORIGINS="https://your-frontend.vercel.app" \
  ai-job-tracker-api
```

---

## 3. Frontend (Vercel)

1. Import the GitHub repo at [vercel.com](https://vercel.com).
2. **Framework preset:** Next.js
3. **Root directory:** `frontend`
4. **Environment variables:**

   | Key | Value |
   |-----|-------|
   | `NEXT_PUBLIC_API_URL` | `https://YOUR-BACKEND-URL` (no trailing slash) |
   | `NEXT_PUBLIC_SITE_URL` | `https://YOUR-APP.vercel.app` |

5. Deploy. After first deploy, update backend `FRONTEND_ORIGINS` if Vercel assigned a preview URL you also need (comma-separate multiple origins).

### Custom domain (optional)

1. Vercel → **Domains** → add `app.yourdomain.com`.
2. Set `NEXT_PUBLIC_SITE_URL` to the custom domain.
3. Update `FRONTEND_ORIGINS` on the backend to include the custom domain.

---

## 4. CORS and auth

- `FRONTEND_ORIGINS` must list every origin that calls the API from the browser (production + preview URLs if needed).
- JWT is stored in `localStorage` and mirrored to a cookie for middleware; both must work over **HTTPS** in production.
- Cookie `secure` behavior follows your deployment — test login → redirect to `/dashboard` after deploy.

---

## 5. Post-deploy verification

```bash
# API health
curl -s https://YOUR-API/docs | head

# Register (example)
curl -X POST https://YOUR-API/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"TestPass123!","full_name":"Test User"}'
```

Manual UI checks:

1. Register / login
2. Create an application on Kanban
3. Upload resume on `/resume`
4. Open `/analytics` with period filters

---

## 6. Environment reference (all services)

### Backend

```env
PROJECT_NAME=AI Job Tracker API
ENVIRONMENT=production
DATABASE_URL=postgresql+psycopg://USER:PASS@HOST:5432/DB
SECRET_KEY=<random-32+-chars>
ACCESS_TOKEN_EXPIRE_MINUTES=10080
FRONTEND_ORIGINS=https://your-app.vercel.app
```

### Frontend

```env
NEXT_PUBLIC_API_URL=https://your-api.railway.app
NEXT_PUBLIC_SITE_URL=https://your-app.vercel.app
```

### Docker Compose (local only)

See root `.env.example` — not used for Vercel/Railway production split.

---

## 7. Troubleshooting

| Symptom | Fix |
|---------|-----|
| CORS errors in browser | Add exact frontend URL to `FRONTEND_ORIGINS` |
| Login works but dashboard empty | Set `NEXT_PUBLIC_API_URL` on Vercel; check API logs |
| 500 on startup | Invalid `DATABASE_URL` or DB not reachable |
| SettingsError on `FRONTEND_ORIGINS` | Use comma-separated list, not invalid JSON |

---

## 8. Updating README demo links

After deploy, edit root [README.md](README.md) **Live demo** table with your URLs and add screenshots to `docs/screenshots/`.
