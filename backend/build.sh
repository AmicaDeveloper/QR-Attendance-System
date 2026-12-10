#!/usr/bin/env bash
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py createcachetable
python manage.py migrate --no-input

if [ -n "$BOOTSTRAP_ADMIN_EMAIL" ] && [ -n "$BOOTSTRAP_ADMIN_PASSWORD" ]; then
    echo "Bootstrapping initial super administrator..."
    python manage.py bootstrap_superadmin
fi
