FROM python:3.13-slim

# No .pyc files, and print logs right away (so "docker compose logs" shows them live)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DJANGO_SETTINGS_MODULE=test_management.settings.prod

WORKDIR /app

# The libraries go first: while requirements.txt does not change, Docker reuses this layer
# and rebuilding after a code change is fast.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# The app runs as a normal user, not as root. These two folders are Docker volumes in
# production (static files for the web server, and the Excel templates).
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/media /app/staticfiles \
    && chown -R app:app /app
USER app

EXPOSE 8000

# On start: apply the database migrations, gather the static files for the web server, and run
# the app with gunicorn.
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py collectstatic --noinput && exec gunicorn test_management.wsgi:application --bind 0.0.0.0:8000 --workers 3 --timeout 60 --access-logfile -"]