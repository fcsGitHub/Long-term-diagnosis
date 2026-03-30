#!/bin/bash
set -e

echo "Waiting for PostgreSQL to be ready..."
until python -c "
import asyncio
import asyncpg
import os

async def check():
    url = os.environ['DATABASE_URL'].replace('postgresql+asyncpg://', '')
    parts = url.split('@')
    userpass = parts[0].split(':')
    hostdb = parts[1].split('/')
    hostport = hostdb[0].split(':')
    await asyncpg.connect(
        host=hostport[0],
        port=int(hostport[1]) if len(hostport) > 1 else 5432,
        user=userpass[0],
        password=userpass[1],
        database=hostdb[1],
    )

asyncio.run(check())
" 2>/dev/null; do
    echo "PostgreSQL not ready yet, retrying in 2s..."
    sleep 2
done
echo "PostgreSQL is ready."

echo "Running Alembic migrations..."
alembic upgrade head

echo "Seeding initial data (skips if already seeded)..."
python scripts/seed_data.py /seed_data || echo "Seed skipped (data may already exist)"

echo "Starting uvicorn..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
