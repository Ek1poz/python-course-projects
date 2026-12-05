#!/bin/bash

set -e

if [ "$1" = "gunicorn" ]; then
    echo "Applying migrations..."
    python manage.py migrate

    echo "Gathering static files..."
    python manage.py collectstatic --noinput
fi

exec "$@"