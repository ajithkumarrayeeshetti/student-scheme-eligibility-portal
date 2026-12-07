# Deployment Guide

## 1. MongoDB Atlas setup

1. Create a free/shared cluster at https://cloud.mongodb.com.
2. **Database Access** → add a database user with a strong password (read/write on your database).
3. **Network Access** → add an IP allowlist entry. For Render, add `0.0.0.0/0` (Render's egress
   IPs aren't static on the free/starter plan) or use Atlas's "Allow access from anywhere" —
   understand this trades some network-level defense-in-depth for deployment simplicity;
   application-level auth (JWT, bcrypt) is still the primary access control.
4. **Database → Connect → Drivers** → copy the connection string, e.g.:
   ```
   mongodb+srv://<user>:<password>@cluster0.xxxxx.mongodb.net/?retryWrites=true&w=majority
   ```
5. Set this as `MONGO_URI` in the backend environment (below). `MONGO_DB_NAME` is a separate var
   (e.g. `student_scheme_portal`) — Atlas connection strings don't include the DB name by default.
6. Collections and indexes are created automatically on backend startup
   (`app/database.py:create_indexes`) — no manual schema setup needed.

## 2. Backend deployment (Render)

**Option A — Render Blueprint (recommended):** push this repo to GitHub, then in Render:
New → Blueprint → select the repo → Render reads `backend/render.yaml` automatically.
Fill in the `sync: false` env vars in the Render dashboard after the first deploy (see checklist
below) — they're intentionally left blank in the blueprint so secrets never get committed.

**Option B — Manual Docker deploy:** New → Web Service → connect the repo → set:
- Root directory: `backend`
- Dockerfile path: `backend/Dockerfile`
- Health check path: `/health`
- Attach a persistent disk mounted at `/app/faiss_data` (1GB is plenty) so the FAISS index
  survives restarts instead of rebuilding from scratch.

## 3. Frontend deployment (Vercel)

1. Import the repo in Vercel, set **Root Directory** to `frontend`.
2. Framework preset: Vite (auto-detected via `frontend/vercel.json`).
3. Set the single required env var: `VITE_API_BASE_URL` = your Render backend URL
   (e.g. `https://ai-scheme-portal-backend.onrender.com`).
4. Deploy. `vercel.json` includes a SPA rewrite (`/* -> /index.html`) so client-side routing
   (React Router) works on refresh/direct links.
5. Back in Render, set the backend's `ALLOWED_ORIGINS` to include your Vercel URL (comma-separated
   if you have both a production and preview domain) — CORS will reject requests otherwise.

## 4. Environment variable checklist

### Backend (`backend/.env` locally, Render dashboard in production)

| Variable | Required | Notes |
|---|---|---|
| `MONGO_URI` | Yes | Atlas connection string (see above) |
| `MONGO_DB_NAME` | Yes | e.g. `student_scheme_portal` |
| `JWT_SECRET_KEY` | Yes | Long random string; **different** from refresh secret |
| `JWT_REFRESH_SECRET_KEY` | Yes | Long random string; **different** from access secret |
| `FRONTEND_URL` | Yes | Used to build email links (verification, password reset) |
| `ALLOWED_ORIGINS` | Yes | Comma-separated frontend origin(s) for CORS — include both the student site and the standalone admin console (`scheme-portal-admin/`) URLs, no wildcards |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USERNAME` / `SMTP_PASSWORD` / `SMTP_FROM_EMAIL` | Recommended | Without these, emails are logged, not sent (see `email_service.py`) |
| `GEMINI_API_KEY` | Recommended | Without it, chatbot/AI-summary falls back to deterministic templates — the app still works, just without generative phrasing |
| `GEMINI_MODEL_NAME` | No | Defaults to `gemini-1.5-flash` |
| `EMBEDDING_MODEL_NAME` | No | Defaults to `all-MiniLM-L6-v2`; without network access to download it, falls back to a deterministic bag-of-words encoder |
| `FAISS_INDEX_DIR` | No | Defaults to `./faiss_data`; mount a persistent volume here in production |
| `ENVIRONMENT` | No | `production` / `development` — affects logging verbosity |
| `DEBUG` | No | Set `false` in production |

### Frontend (`frontend/.env` locally, Vercel dashboard in production)

| Variable | Required | Notes |
|---|---|---|
| `VITE_API_BASE_URL` | Yes | Full URL of the deployed backend, no trailing slash |

## 5. Post-deploy checklist

- [ ] Hit `GET /health` on the backend — should return `{"success": true, "status": "healthy"}`.
- [ ] Register a test student, confirm the verification email arrives (or is logged, if SMTP unset).
- [ ] Log in as that student, complete the profile, confirm the dashboard loads.
- [ ] Create an admin account directly in MongoDB (no public admin-registration endpoint by
      design — see `app/models/admin.py`) using a one-off script with `hash_password()` from
      `app/core/security.py`, or reuse `backend/scripts/seed_e2e_data.py` as a template.
- [ ] Log in as admin, create a scheme, confirm it appears in the student dashboard.
- [ ] Trigger `POST /api/search/reindex` once after the first schemes exist, so semantic search
      has something to search.
- [ ] Confirm the APScheduler jobs are registered (check backend logs on startup for
      "Scheduler started: weekly scheme scrape... daily deadline reminders...").
