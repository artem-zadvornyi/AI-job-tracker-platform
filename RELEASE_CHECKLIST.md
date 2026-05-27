# Release checklist (pre-push)

Use this list before making the repository **public** on GitHub or tagging `v1.0.0`.

## Secrets & git hygiene

- [ ] `.env` is **not** tracked (`git check-ignore -v .env`)
- [ ] `backend/.env` is **not** tracked
- [ ] `frontend/.env.local` is **not** tracked
- [ ] Only `*.example` env templates are committed
- [ ] No API keys, `SECRET_KEY`, or production passwords in git history
- [ ] `node_modules/`, `.next/`, `.venv/` are ignored
- [ ] `*.db` / `backend/ai_job_tracker.db` are ignored
- [ ] `backend/uploads/*` (except `.gitkeep`) are ignored
- [ ] `postgres_data/` / `docker-data/` are ignored

Quick audit:

```bash
git status
git ls-files | grep -E '\.env$|\.env\.local$|\.db$|node_modules|\.next'
# Should return nothing sensitive
```

## Build & runtime

- [ ] `cd frontend && npm run build` succeeds
- [ ] `cd backend && python -c "from app.main import app"` succeeds
- [ ] `docker compose config` validates
- [ ] `docker compose up --build` — register, login, dashboard load

## Documentation

- [ ] [README.md](README.md) updated (demo URL, screenshots)
- [ ] [LICENSE](LICENSE) present (MIT)
- [ ] [CONTRIBUTING.md](CONTRIBUTING.md) present
- [ ] [DEPLOYMENT.md](DEPLOYMENT.md) and [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) present
- [ ] Screenshots added under `docs/screenshots/`
- [ ] GitHub repo description set (see below)

## GitHub repository settings

**Description** (paste into repo About):

```text
AI-powered fullstack SaaS platform with job tracking, resume matching, analytics, Kanban pipeline, Docker, PostgreSQL, FastAPI, and Next.js.
```

**Topics (suggested):** `nextjs`, `fastapi`, `postgresql`, `docker`, `job-tracker`, `saas`, `kanban`, `typescript`, `python`

- [ ] Default branch: `main`
- [ ] License: MIT (via LICENSE file)
- [ ] Issues enabled (optional)

## Optional polish

- [ ] Add GitHub social preview image
- [ ] Pin README demo link after deploy
- [ ] Create `v1.0.0` release with notes

---

## First commit & push (commands)

Run from the project root after reviewing the checklist:

```bash
cd "/Users/artem/Desktop/Programming/My Projects/ai_job_tracker_platform"

# Initialize git if needed
git init
git branch -M main

# Stage release files (secrets should stay ignored)
git add .
git status   # verify no .env, .db, node_modules, .next

# First commit
git commit -m "$(cat <<'EOF'
Prepare repository for public GitHub release.

Add professional README, MIT license, contributing and deployment docs,
screenshot placeholders, and expanded gitignore for secrets and artifacts.
EOF
)"

# Create repo on GitHub (CLI) — or create manually on github.com
gh repo create ai-job-tracker-platform --public --source=. --remote=origin --push

# OR if remote already exists:
git remote add origin https://github.com/YOUR_USERNAME/ai-job-tracker-platform.git
git push -u origin main
```

Replace `YOUR_USERNAME` and repo name with your GitHub account.
