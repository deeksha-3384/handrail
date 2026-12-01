
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY agent/requirements.txt agent/requirements.txt

RUN pip install --no-cache-dir \
    -r agent/requirements.txt

COPY agent ./agent
COPY contracts ./contracts
COPY attacks ./attacks
COPY seed ./seed

ENV MOCK_MODE=true

EXPOSE 8100

CMD ["sh", "-c", "exec uvicorn agent.main:app --host 0.0.0.0 --port ${PORT:-8100} --workers 1"]
