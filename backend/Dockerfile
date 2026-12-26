# syntax=docker/dockerfile:1
# Build from the repo root so the rescue settings in tenants/ are included:
#   docker build -f backend/Dockerfile .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GOOGLE_GENAI_USE_VERTEXAI=TRUE

WORKDIR /app/backend

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ .
COPY tenants/ /app/tenants/

ENV PORT=8080

CMD ["python", "main.py"]
