#!/bin/sh
set -eu

mkdir -p "${UPLOAD_DIR:-/var/data/uploads}"
chown jobshield:jobshield "${UPLOAD_DIR:-/var/data/uploads}"
exec gosu jobshield uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-10000}"
