FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
COPY integrations/requirements.txt integrations/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt -r integrations/requirements.txt

COPY backend ./backend
COPY contracts ./contracts
COPY integrations ./integrations
COPY seed ./seed

ENV MOCK_MODE=true
EXPOSE 8000
CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]