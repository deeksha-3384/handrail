# Deploying Handrail

## 1. Deployment architecture

Handrail consists of four services:

- Frontend: Next.js, port 3000.
- Backend: FastAPI, port 8000.
- Agent: private FastAPI service, port 8100.
- Database: PostgreSQL 16 with persistent storage.

The frontend communicates with the backend. The backend communicates with the agent and PostgreSQL through internal networks.

The agent and PostgreSQL must not have public endpoints.

## 2. Mandatory initial deployment settings

```env
MOCK_MODE=true
REAL_GATEWAY=true
HANDRAIL_MCP_ENABLED=false
```

Real Google operations and external MCP must remain disabled until separately authorized and verified.

## 3. Local Docker deployment

Prerequisites:

- Docker Desktop with WSL2 on Windows.
- Docker Compose.
- Git.

From the repository root:

```bash
docker compose -f deploy/docker-compose.yml config --quiet
docker compose -f deploy/docker-compose.yml build
docker compose -f deploy/docker-compose.yml up -d
docker compose -f deploy/docker-compose.yml ps
```

Local URLs:

- Frontend: http://localhost:3000
- Backend health: http://localhost:8000/v1/healthz
- Arena injection: http://localhost:3000/inject

Agent and database ports are not published to the host.

## Verification status and current limitations

### PostgreSQL

PostgreSQL 16.16 application-level acceptance testing passed all eight required checks.

- All 17 database tables initialized successfully.
- Previously failing database-backed endpoints return HTTP 200.
- Gateway proposal creation returns HTTP 202 with approval required.
- Application-generated audit logging verified.
- Existing and newly created records persist across backend restarts.
- All five tested database fingerprints remain identical after restart.
- No duplicate or overwritten records detected in the tested tables.
- PostgreSQL seed compatibility fix 644cda5 has been merged into main.

### Frontend

The combined Next.js production build passed, including generation of all 14 static pages.

The production dependency audit reported one critical and one high severity vulnerability. Security assessment is required before public exposure.

### Deployment security

Local verification confirmed private agent and database networking, disabled MCP route registration and rejection of external dataset evaluation with HTTP 403.

The shared mock environment requires appropriate access restrictions before public deployment.

Initial deployment settings:

- MOCK_MODE=true
- REAL_GATEWAY=true
- HANDRAIL_MCP_ENABLED=false

Real Google operations remain disabled pending controlled OAuth verification.

Railway and Vercel runtime verification remains pending.

## 5. Railway deployment

Create three services in the same Railway project and environment:

- PostgreSQL
- Handrail backend
- Handrail agent

Deploy the backend and agent from the approved GitHub revision.

Backend configuration file:

`/deploy/railway.json`

Agent configuration file:

`/deploy/railway.agent.json`

Both application services require the repository root as their build context.

### Backend environment

```env
APP_ENV=staging
MOCK_MODE=true
REAL_GATEWAY=true
HANDRAIL_MCP_ENABLED=false
PORT=8000
DATABASE_URL=<private PostgreSQL connection URL>
SESSION_SECRET=<private random secret>
AGENT_SERVICE_KEY=<private shared agent key>
AGENT_SERVICE_URL=http://<agent-private-domain>:8100
ALLOWED_ORIGINS=https://<frontend-domain>
INJECT_RATE_LIMIT=5
```

### Agent environment

```env
APP_ENV=staging
MOCK_MODE=true
PORT=8100
HANDRAIL_API_URL=http://<backend-private-domain>:8000/v1
AGENT_SERVICE_KEY=<same private shared agent key>
```

Generate public networking only for the backend, subject to deployment security verification.

Keep the agent and PostgreSQL private.

Never commit actual database credentials, session secrets, service keys, Google credentials or LLM keys.

## 6. Vercel deployment

Import the approved GitHub repository.

- Root directory: frontend
- Framework: Next.js
- Build command: npm run build
- Install command: npm ci

Configure:

```env
NEXT_PUBLIC_API_URL=https://<backend-domain>/v1
```

Set the final Vercel origin in the backend ALLOWED_ORIGINS setting.

Public deployment requires frontend dependency security review.

## 7. Verification checklist

- Backend health returns HTTP 200.
- Agent health is reachable through private networking.
- Backend uses PostgreSQL.
- Database schema is initialized.
- Proposal creation works.
- Audit logging works.
- Proposal and audit records survive backend restarts.
- Restarting does not duplicate or overwrite existing records.
- Dataset evaluation is inaccessible externally.
- External MCP is disabled.
- Real Google operations are disabled.
- Agent and database have no public endpoints.
- Frontend production build and runtime integration pass.

## 8. QR code

After the final frontend deployment URL is confirmed:

```bash
python scripts/make_qr.py https://<frontend-domain>/inject
```

Commit the regenerated QR image and redeploy the frontend.

Verify the QR using a separate device.

## 9. Current limitations

At the initial PostgreSQL verification revision, demo seeding failed due to a foreign-key insertion-order violation. Backend owner investigation is in progress.

Application-level proposal and audit persistence must be verified after the fix.

The combined frontend production build passes, with non-blocking React Hook warnings. Dependency security findings require frontend-owner review before public deployment.

Real OAuth requires a separately verified same-site or same-origin architecture.

External MCP is reserved for the controlled local demonstration until further authorization.