import os

SECRET_KEY = os.environ["DJANGO_SECRET"]
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1,identity").split(",")
ROOT_URLCONF = "identity.urls"
INSTALLED_APPS = ["rest_framework", "identity"]
TIME_ZONE = "UTC"
USE_TZ = True
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": os.getenv("DB_HOST", "postgres"),
        "PORT": os.getenv("DB_PORT", "5432"),
        "NAME": "identity",
        "USER": os.getenv("DB_USER", "identity_app"),
        "PASSWORD": os.environ["DB_PASSWORD"],
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {"options": "-c lock_timeout=3000 -c statement_timeout=10000"},
    }
}
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
}
INSTALLED_APPS += ["django.contrib.auth", "django.contrib.contenttypes"]
AUTH_USER_MODEL = "identity.Rider"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
        "UserAttributeSimilarityValidator",
    )
]

INSTALLED_APPS += [
    "django.contrib.admin",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
STATIC_URL = "/identity/static/"
WHITENOISE_USE_FINDERS = True
SESSION_COOKIE_NAME = "identity_session"
SESSION_COOKIE_PATH = "/identity/admin/"
CSRF_COOKIE_NAME = "identity_csrf"
CSRF_COOKIE_PATH = "/identity/admin/"

# Only enable on a TLS-serving deployment. The local gateway uses loopback HTTP.
if os.getenv("RIDEMESH_HTTPS") == "1":
    if not os.getenv("ALLOWED_HOSTS") or any(
        not host.strip() or "*" in host for host in ALLOWED_HOSTS
    ):
        raise ValueError("Set explicit ALLOWED_HOSTS for HTTPS deployments")
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 3600
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # Reserved for domains whose entire subdomain tree is HTTPS-only.
    if os.getenv("RIDEMESH_HSTS_PRELOAD") == "1":
        SECURE_HSTS_SECONDS = 31536000
        SECURE_HSTS_INCLUDE_SUBDOMAINS = True
        SECURE_HSTS_PRELOAD = True
