#!/bin/sh
# Container entrypoint.
#
# Hosting platforms mount persistent volumes as root, which would leave the
# unprivileged application user unable to write stored result documents. When we
# start as root we repair ownership of the storage volume, apply migrations, and
# then drop to the unprivileged user before serving traffic.
set -eu

STORAGE_DIR="${DOCUMENT_STORAGE_DIR:-/app/backend/storage/documents}"
APP_UID=10001
APP_GID=10001

run_migrations() {
  echo "applying database migrations" >&2
  alembic upgrade head
}

if [ "$(id -u)" = "0" ]; then
  mkdir -p "$STORAGE_DIR" 2>/dev/null || true
  chown -R "$APP_UID:$APP_GID" /app/backend/storage 2>/dev/null || true

  run_migrations

  if command -v setpriv >/dev/null 2>&1; then
    exec setpriv --reuid="$APP_UID" --regid="$APP_GID" --init-groups "$@"
  fi

  echo "warning: setpriv is unavailable; continuing as root" >&2
  exec "$@"
fi

run_migrations
exec "$@"
