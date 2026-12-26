"""Django settings for the Hush anonymous speech API.

No auth, session, or admin apps are installed: the server literally cannot
issue cookies or store account state.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-do-not-use-in-production")
DEBUG = os.environ.get("DJANGO_DEBUG", "false").lower() in ("1", "true", "yes")
ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,.onrender.com").split(",")
    if h.strip()
]

INSTALLED_APPS = []
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "hush.middleware.NoIpMiddleware",
]
ROOT_URLCONF = "hush.urls"
WSGI_APPLICATION = "hush.wsgi.application"

# Security headers. TLS is terminated at the edge on Render.
SECURE_SSL_REDIRECT = os.environ.get("DJANGO_SECURE_SSL_REDIRECT", "false").lower() in (
    "1", "true", "yes"
)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "no-referrer"
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# Minimal logging without REMOTE_ADDR or request-body logging.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}

USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

HUSH_MAX_POST_CHARS = int(os.environ.get("HUSH_MAX_POST_CHARS", "2000"))
HUSH_MAX_COMMENT_CHARS = int(os.environ.get("HUSH_MAX_COMMENT_CHARS", "1000"))
HUSH_MIN_POST_INTERVAL_S = int(os.environ.get("HUSH_MIN_POST_INTERVAL_S", "3"))
HUSH_MAX_WRITES_PER_WINDOW = int(os.environ.get("HUSH_MAX_WRITES_PER_WINDOW", "60"))
HUSH_WINDOW_SECONDS = int(os.environ.get("HUSH_WINDOW_SECONDS", "60"))
HUSH_RELAY_URL = os.environ.get("HUSH_RELAY_URL", "")
