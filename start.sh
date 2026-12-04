#!/bin/sh
set -e
PORT="${PORT:-8000}"
DB="/app/backend/database/app_data.db"
CMD="python -m uvicorn backend.main:app --host 0.0.0.0 --port ${PORT} --workers 1"

if [ -n "$LITESTREAM_BUCKET" ]; then
  # Restore the latest copy from the bucket (skipped on the very first run or if a DB already exists).
  litestream restore -if-db-not-exists -if-replica-exists -config /app/litestream.yml "$DB"
  exec litestream replicate -config /app/litestream.yml -exec "$CMD"
else
  echo "WARNING: LITESTREAM_BUCKET not set, data will be lost on restart."
  exec $CMD
fi