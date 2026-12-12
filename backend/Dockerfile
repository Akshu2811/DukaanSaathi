FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini .
COPY alembic ./alembic
COPY app ./app
# Owner management (Round 3, Module 4): docker compose exec backend python scripts/manage_users.py ...
COPY scripts/manage_users.py ./scripts/manage_users.py

RUN mkdir -p /app/data
EXPOSE 8000

# Apply migrations first, then serve. The SQLite file lives on the /app/data volume.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000"]
