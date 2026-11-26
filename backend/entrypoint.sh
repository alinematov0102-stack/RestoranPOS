#!/bin/sh
set -e

python manage.py migrate --noinput
python manage.py collectstatic --noinput

# Production bootstrap: create the first admin from env (idempotent, no demo data).
if [ -n "$ADMIN_USERNAME" ] && [ -n "$ADMIN_PASSWORD" ]; then
  python manage.py create_admin
fi

# Demo data only on explicit request (never in production).
if [ "$SEED_DEMO" = "1" ]; then
  python manage.py seed_demo --password "${SEED_PASSWORD:-Admin12345!}"
fi

exec "$@"
