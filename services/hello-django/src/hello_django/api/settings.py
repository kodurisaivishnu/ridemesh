"""Django settings for the hello service: as little of Django as one JSON route needs.

Django reads this module once, at start-up, from DJANGO_SETTINGS_MODULE (set in the Dockerfile).
"""

# Never True in a container: a debug error page shows settings and source code to the client.
DEBUG = False

# Django answers 400 to any request whose Host header is not listed here (protection against
# Host header attacks, which would matter once Django builds absolute URLs, e.g. in emails).
# localhost: through Traefik, which passes the client's Host on (localhost:8080; the port is
# ignored). 127.0.0.1: the Compose healthcheck, which calls the container directly.
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

ROOT_URLCONF = "hello_django.api.urls"

# No apps, no middleware, no database: no admin, auth, sessions or CSRF. The OpenTelemetry
# instrumentation adds its own middleware to this list at start-up.
INSTALLED_APPS: list[str] = []
MIDDLEWARE: list[str] = []
DATABASES: dict[str, dict[str, str]] = {}

# No SECRET_KEY: only signing uses it (sessions, CSRF, password reset, signed cookies), and none
# of that is installed. Django raises ImproperlyConfigured the moment anything reads it, so a
# feature that needs it fails loudly instead of running with a weak key. Checked on day 4.

USE_TZ = True
TIME_ZONE = "UTC"
