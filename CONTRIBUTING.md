# Contributing to AI Job Tracker

Thank you for your interest in contributing. This document covers how to set up your environment, our expectations for pull requests, and how to report issues.

## Code of conduct

Be respectful, constructive, and inclusive. Harassment or discrimination is not tolerated.

## Ways to contribute

- Report bugs with clear reproduction steps
- Suggest features via GitHub Issues
- Fix bugs or implement approved features via pull requests
- Improve documentation (README, deployment guides, comments)
- Add screenshots or polish UX copy

## Development setup

1. Fork and clone the repository.
2. Choose **Docker Compose** (recommended) or **local** setup — see [README.md](README.md).
3. Copy env templates only (never commit real secrets):
   - `cp .env.example .env` (optional for Docker)
   - `cp backend/.env.example backend/.env`
   - `cp frontend/.env.local.example frontend/.env.local`
4. Verify the stack:
   ```bash
   cd frontend && npm run build
   cd ../backend && source .venv/bin/activate && python -c "from app.main import app"
   docker compose config
   ```

## Branch naming

- `feature/short-description`
- `fix/issue-description`
- `docs/what-changed`

## Commit messages

Use clear, imperative subjects:

- `Add kanban touch sensor for mobile drag`
- `Fix CORS parsing for FRONTEND_ORIGINS`
- `Docs: expand Railway deployment steps`

## Pull request process

1. Open an issue for large changes (optional but appreciated).
2. Keep PRs focused — one concern per PR when possible.
3. Update README or deployment docs if behavior or env vars change.
4. Ensure no secrets, `.env` files, `node_modules`, `.next`, or database files are included.
5. Confirm `npm run build` passes in `frontend/`.
6. Describe **what** changed and **how to test** in the PR body.

## Coding standards

### Python (backend)

- Type hints on public functions
- Pydantic schemas for request/response bodies
- Business logic in `services/`, DB access in `repositories/`
- Follow existing FastAPI route patterns under `app/api/routes/`

### TypeScript (frontend)

- Prefer Server Components where data is fetched server-side; use `"use client"` only when needed
- Shared types in `frontend/types/`
- API calls through `frontend/lib/api.ts`
- Match existing Tailwind + shadcn patterns

## Security

- Do not commit API keys, `SECRET_KEY`, or production database URLs
- Report security issues privately to the maintainer (do not open a public issue with exploit details)

## License

By contributing, you agree that your contributions will be licensed under the [MIT License](LICENSE).
