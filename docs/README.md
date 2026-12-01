# Handrail

A privacy-conscious MCP security gateway for AI agents: agents can propose
actions, but only trusted actions execute. See the team contract and final plan
for the full design.

## Run it locally (no Google account, no LLM key)

Everything works with `MOCK_MODE=true`, which is the default.

Windows (CMD):

    py -3.12 -m venv .venv
    .venv\Scripts\activate
    pip install -r backend\requirements.txt -r integrations\requirements.txt
    python -m uvicorn backend.app.main:app --reload --port 8000

Then open http://localhost:8000/docs. Restarting the server resets demo data.

Optional, with Docker:

    docker compose -f deploy/docker-compose.yml up --build

## Tests and smoke check

    python -m pytest backend\tests integrations\tests -q
    bash scripts/smoke.sh        # with the backend running

## Folders

| Folder | Contents |
|---|---|
| `backend/` | gateway, policy engine, execution, audit (FastAPI) |
| `integrations/` | real and mock Google clients |
| `seed/` | 12 benign emails and contacts used in mock mode |
| `deploy/` | Dockerfile, compose, Railway config |
| `docs/` | this README, Google setup, demo script |
| `contracts/` | shared schemas and fixtures |

## Real Google (optional)

Follow `docs/GOOGLE_SETUP.md`, then set `MOCK_MODE=false` and the Google
variables from `.env.example`. Never commit `.env` or any credentials.