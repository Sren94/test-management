from .base import *  # noqa: F401,F403
from .base import env

# ---- core ----------------------------------------------------------------
DEBUG = False
SECRET_KEY = env("SECRET_KEY")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS")

# Origins (with https://) the browser may post forms from, e.g. https://matrices.example.com
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["CONN_MAX_AGE"] = 60  # keep the connection open between requests

# Uploaded files: in production they live outside the code (a Docker volume), so the folder is
# required. They are NOT served to the public: the app only reads the Excel template from there.
MEDIA_ROOT = Path(env("MEDIA_ROOT"))  # noqa: F405

# ---- HTTPS ---------------------------------------------------------------
# The reverse proxy (Caddy) ends the HTTPS connection and tells Django it was HTTPS with this
# header. USE_HTTPS=False is only for testing over http://localhost on your own computer.
USE_HTTPS = env.bool("USE_HTTPS", default=True)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = USE_HTTPS
CSRF_COOKIE_SECURE = USE_HTTPS
SECURE_SSL_REDIRECT = USE_HTTPS

# HSTS tells browsers to use only HTTPS for this site. Start with 0 (off); raise it (for example
# 31536000, one year) only when the site has been working well over HTTPS for a while.
SECURE_HSTS_SECONDS = env.int("HSTS_SECONDS", default=0)

# ---- application ---------------------------------------------------------
# Live refresh of the matrix detail page: every 5 minutes in production (base.py has 3 seconds
# for testing).
MATRIX_SYNC_INTERVAL_MS = 5 * 60 * 1000

# ---- logs ----------------------------------------------------------------
# Everything goes to the console: Docker keeps it (see it with "docker compose logs").
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "{asctime} {levelname} {name} {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}