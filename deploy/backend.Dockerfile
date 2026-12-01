
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
COPY integrations/requirements.txt integrations/requirements.txt

RUN pip install --no-cache-dir \
    -r backend/requirements.txt \
    -r integrations/requirements.txt

COPY backend ./backend
COPY contracts ./contracts
COPY integrations ./integrations
COPY seed ./seed
COPY attacks ./attacks

ENV MOCK_MODE=true \
    REAL_GATEWAY=true \
    HANDRAIL_MCP_ENABLED=false

EXPOSE 8000

CMD ["sh", "-c", "python -c 'from backend.app.db.session import init_db; init_db()' && exec uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --no-proxy-headers"]
