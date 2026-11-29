"""The WSGI entry point gunicorn loads: hello_django.api.wsgi:application."""

import os

from django.core.wsgi import get_wsgi_application

# The Dockerfile sets it too; this default makes `gunicorn hello_django.api.wsgi:application`
# work on the laptop without it.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hello_django.api.settings")

application = get_wsgi_application()
