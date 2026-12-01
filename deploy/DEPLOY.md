# Deploying Handrail

Do this after the backend and frontend PRs are merged to `main`.
Coordinate with Deeksha J (backend) and Deeksha V K (frontend).

## Backend on Railway

1. Railway > New Project > Deploy from GitHub repo > `handrail`.
2. Service settings > Config as code path: `/deploy/railway.json`.
3. Variables (never commit these):
   - `MOCK_MODE` = `true` (for a stable demo; `false` only with Google set up)
   - `APP_ENV` = `staging`
   - `SESSION_SECRET` = a long random string
   - `AGENT_SERVICE_KEY` = a long random string, shared with the agent
   - `ALLOWED_ORIGINS` = the Vercel URL, e.g. `https://handrail.vercel.app`
   - `DATABASE_URL` = from a Railway Postgres add-on (optional while mock)
4. Settings > Networking > Generate Domain.
5. Check: `https://<railway-domain>/v1/healthz` returns status ok.

## Frontend on Vercel

1. Vercel > Add New Project > import the repo.
2. Root Directory: `frontend`. Framework: Next.js (settings match `deploy/vercel.json`).
3. Environment variable: `NEXT_PUBLIC_API_URL` = `https://<railway-domain>/v1`.
4. Deploy, then add the Vercel URL to `ALLOWED_ORIGINS` on Railway and redeploy it.

## After deploying

1. Run the smoke test against staging:
   `bash scripts/smoke.sh https://<railway-domain>/v1`
2. Generate the QR for the live inject page:
   `python scripts/make_qr.py https://<vercel-domain>/inject`
   then commit the new PNG and redeploy the frontend.
3. If real Google is used: add `https://<railway-domain>/v1/auth/google/callback`
   as an authorized redirect URI in Google Cloud and set `GOOGLE_REDIRECT_URI`.