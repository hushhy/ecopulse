# Stage 1: Build the React + TypeScript + Tailwind UI
FROM node:20-slim AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Unified FastAPI + ML + Telegram Bot runtime serving built UI
FROM python:3.11-slim
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    APP_NAME=EcoPulse \
    VERIFICATION_MODE=zero_api_key

# libgomp1 is required by XGBoost on Debian slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-prod.txt ./
RUN pip install --no-cache-dir -r requirements-prod.txt

COPY backend/app ./backend/app
COPY data/processed ./data/processed
COPY ml/artifacts ./ml/artifacts
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

# Create writable runtime directory and run as non-root user
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /app/backend/data/uploads \
    && chown -R appuser:appuser /app/backend/data

USER appuser
EXPOSE 8000

CMD ["python", "-c", "import os, uvicorn; uvicorn.run('backend.app.main:app', host='0.0.0.0', port=int(os.getenv('PORT', '8000')))"]
