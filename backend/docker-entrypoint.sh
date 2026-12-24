#!/bin/sh
set -eu

mkdir -p "${UPLOAD_DIR:-/tmp/jobshield-uploads}"
chown jobshield:jobshield "${UPLOAD_DIR:-/tmp/jobshield-uploads}"

if [ "${RUN_MIGRATIONS:-false}" = "true" ]; then
    : "${DATABASE_URL:?DATABASE_URL must be configured in the Render environment}"
    : "${MIGRATION_DATABASE_URL:?MIGRATION_DATABASE_URL must be set to the direct Neon connection URL for Alembic}"
    case "$MIGRATION_DATABASE_URL" in
        *-pooler.*) echo "MIGRATION_DATABASE_URL must use a direct Neon endpoint without -pooler" >&2; exit 1 ;;
    esac
    DATABASE_URL="$MIGRATION_DATABASE_URL" alembic upgrade head
fi

exec gosu jobshield uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-10000}"
