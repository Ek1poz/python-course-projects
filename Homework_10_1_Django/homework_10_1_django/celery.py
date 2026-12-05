"""Celery application configuration for the Django project."""

import os

from celery import Celery

os.environ.setdefault(
    'DJANGO_SETTINGS_MODULE',
    'homework_10_1_django.settings.development',
)

app = Celery('homework_10_1_django')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()
