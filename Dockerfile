FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./backend/
COPY frontend/ ./frontend/
COPY sandbox-images/ ./sandbox-images/

RUN mkdir -p /app/backend/data

EXPOSE 8000

# MUST remain 1 worker so in-memory queue.Queue, rate limiter, and RLock file locks stay single-process.
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
