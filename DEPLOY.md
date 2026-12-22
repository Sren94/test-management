# DEPLOY / Despliegue

[Español](#español) · [English](#english)

---

## Español

### 1. Qué es

Stack de 3 contenedores definido en `docker-compose.yml`:

| Servicio | Qué hace |
|---|---|
| `db` | PostgreSQL 17. Datos en el volumen `pgdata`. |
| `web` | Django 5.2 + Gunicorn (3 workers). Al arrancar corre `migrate` y `collectstatic`. |
| `caddy` | Proxy inverso: HTTPS automático (si hay dominio), sirve `/static`, reenvía el resto a `web`. **No sirve `media/`.** |

Volúmenes: `pgdata`, `media_data`, `static_data`, `caddy_data`, `caddy_config`.

### 2. Qué va a Git y qué no

| Va a Git | NO va a Git (y por qué) |
|---|---|
| Código, `templades/`, `migrations/`, `requirements.txt` (versiones fijas) | `.env`, `.env.tunnel`, `.env.docker-test`: contienen secretos |
| `Dockerfile`, `.dockerignore`, `Caddyfile`, `docker-compose.yml` | `docker-compose.local.yml`, `docker-compose.tunnel.yml`, `Dockerfile.local`: ajustes de una laptop concreta |
| `.env.example` (valores falsos) | `wheels/`: paquetes descargados, solo para redes que bloquean pip |
| `.gitignore` | `media/` (incluye `Plantilla.xlsx`), `venv/`, `staticfiles/`: datos o archivos regenerables |

Regla: **nunca** subir un `.env` real ni servir `media/` públicamente.

### 3. Variables de entorno

Las 13 variables están en `.env.example`:

`DJANGO_SETTINGS_MODULE`, `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `USE_HTTPS`, `HSTS_SECONDS`, `LOG_LEVEL`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DATABASE_URL`, `MEDIA_ROOT`, `DOMAIN`.

Importante: la clave de `DATABASE_URL` **debe ser igual** a `POSTGRES_PASSWORD`. Postgres solo guarda la clave la primera vez que crea el volumen; si luego cambias el `.env`, hay que cambiarla también en la base (ver "Problemas comunes").

Generar valores (PowerShell):

```powershell
# SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(50))"
# POSTGRES_PASSWORD (24 caracteres alfanuméricos, seguros dentro de una URL)
-join ((48..57)+(65..90)+(97..122) | Get-Random -Count 24 | ForEach-Object {[char]$_})
```

### 4. Primera vez

**Opción A: servidor con dominio y HTTPS (Ubuntu / VPS)**

1. Instalar Docker Engine y el plugin Compose. Abrir puertos 80 y 443. Crear el registro DNS `A` del dominio hacia la IP del servidor.
2. `git clone` y `git checkout deploy_docker`.
3. `cp .env.example .env` y llenarlo. Con dominio: `DOMAIN=tu-dominio.com`, `ALLOWED_HOSTS=tu-dominio.com`, `CSRF_TRUSTED_ORIGINS=https://tu-dominio.com`, `USE_HTTPS=True`.
4. `docker compose up -d --build`
5. `docker compose exec web python manage.py createsuperuser`
6. Copiar la plantilla: `docker compose cp media/Plantilla.xlsx web:/app/media/Plantilla.xlsx`

**Opción B: laptop + túnel de Cloudflare (sin dominio, gratis, para pruebas)**

La laptop no necesita IP pública ni abrir puertos del módem. El túnel sale desde tu equipo hacia Cloudflare.

1. Crear `.env.tunnel` (ignorado por Git) con estos valores y claves propias:

```
DJANGO_SETTINGS_MODULE=test_management.settings.prod
SECRET_KEY=<generada>
ALLOWED_HOSTS=.trycloudflare.com,localhost,127.0.0.1
CSRF_TRUSTED_ORIGINS=https://*.trycloudflare.com,http://localhost
USE_HTTPS=False
HSTS_SECONDS=0
LOG_LEVEL=INFO
POSTGRES_DB=testmgmt
POSTGRES_USER=testmgmt
POSTGRES_PASSWORD=<generada>
DATABASE_URL=postgres://testmgmt:<la misma clave>@db:5432/testmgmt
MEDIA_ROOT=/app/media
DOMAIN=:80
```

2. Crear `docker-compose.tunnel.yml` (ignorado por Git). Hace que Caddy solo escuche en la propia laptop:

```yaml
services:
  web:
    env_file: !override [.env.tunnel]
  caddy:
    ports: !override ["127.0.0.1:80:80"]
```

3. Descargar `cloudflared.exe` (Cloudflare) y guardarlo fuera del proyecto.

### 5. Uso diario (laptop + túnel)

Abrir Docker Desktop. Ventana 1, en la carpeta del proyecto:

```powershell
function dc { docker compose -p tm --env-file .env.tunnel -f docker-compose.yml -f docker-compose.tunnel.yml @args }
dc up -d
dc ps
```

Ventana 2 (dejarla abierta):

```powershell
& "RUTA\cloudflared.exe" tunnel --url http://localhost:80
```

Copiar la URL `https://xxxx.trycloudflare.com` y compartirla. **Cambia cada vez que se reinicia el túnel.**

Bajar el servicio: `Ctrl + C` en la ventana del túnel y luego:

```powershell
dc down
```

**Nunca usar `dc down -v`: borra la base de datos.**

| Qué | Comando |
|---|---|
| Estado | `dc ps` |
| Logs | `dc logs web --tail 30` |
| Reiniciar la app | `dc restart web` (no vuelve a leer el `.env`; para eso usar `dc up -d web`) |
| Crear superusuario | `dc exec web python manage.py createsuperuser` |

La laptop debe estar encendida, con internet y sin suspenderse (`powercfg /change standby-timeout-ac 0`). Si se suspende o apaga, la web se cae; los datos no se pierden.

### 6. Respaldo y restauración

```powershell
dc exec -T db sh -c "pg_dump -U testmgmt -Fc testmgmt > /tmp/backup.dump"
docker cp tm-db-1:/tmp/backup.dump "$env:USERPROFILE\Documents\backup.dump"
```

Restaurar (reemplaza los datos actuales):

```powershell
docker cp "$env:USERPROFILE\Documents\backup.dump" tm-db-1:/tmp/backup.dump
dc exec -T db pg_restore -U testmgmt -d testmgmt --clean --if-exists /tmp/backup.dump
```

Los archivos de `media/` (plantilla) no están en ese respaldo: guardar `Plantilla.xlsx` aparte.

### 7. Cambiar la plantilla Excel

Editar `media/Plantilla.xlsx` en local y copiarla de nuevo:

```powershell
dc cp media/Plantilla.xlsx web:/app/media/Plantilla.xlsx
```

El código escribe en celdas fijas (título A2, estado C10, tablas desde la fila 12, historial filas 23-27, canales filas 33-37). Si cambias el diseño de la plantilla, hay que cambiar el código.

### 8. Actualizar la app

```powershell
git pull
dc up -d --build
```

Las migraciones se aplican solas al arrancar `web`.

### 9. Problemas comunes

| Síntoma | Causa y solución |
|---|---|
| `failed to connect to the docker API` | Docker Desktop está cerrado. Abrirlo y esperar "Engine running". |
| `password authentication failed for user "testmgmt"` | La clave de la base no coincide con el `.env`. Poner la misma clave en `POSTGRES_PASSWORD` y `DATABASE_URL`, y alinear la base: `"ALTER USER testmgmt PASSWORD :'pw';" \| dc exec -T db psql -U testmgmt -d testmgmt -v pw="<clave>"`, luego `dc up -d web`. No borra datos. |
| `DisallowedHost` o error CSRF | Revisar `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS` del `.env`. |
| `pip` se cuelga dentro de `docker build` | Red o antivirus que interfiere con el tráfico de Docker. Alternativa: descargar los paquetes desde Windows con `pip download -r requirements.txt -d wheels --platform manylinux2014_x86_64 --platform manylinux_2_28_x86_64 --python-version 3.13 --implementation cp --only-binary=:all:` e instalarlos con `pip install --no-index --find-links` en un `Dockerfile.local` (ignorado por Git). |
| `docker pull` falla con `context deadline exceeded` | `docker pull mirror.gcr.io/library/caddy:2` y luego `docker tag mirror.gcr.io/library/caddy:2 caddy:2`. |

### 10. Seguridad y límites

- Confirmar con la empresa que se pueden alojar los datos fuera de su red. Mientras no haya permiso, usar solo datos de prueba.
- No compartir el token del túnel ni subir ningún `.env`.
- El túnel rápido de Cloudflare no tiene garantía de disponibilidad, cambia de URL en cada arranque y limita las peticiones a 100 MB.
- Para una URL estable hace falta un dominio y un túnel con nombre, o un servidor con IP pública.

---

## English

### 1. Overview

Three-container stack defined in `docker-compose.yml`:

| Service | Purpose |
|---|---|
| `db` | PostgreSQL 17. Data in the `pgdata` volume. |
| `web` | Django 5.2 + Gunicorn (3 workers). Runs `migrate` and `collectstatic` on start. |
| `caddy` | Reverse proxy: automatic HTTPS (when a domain is set), serves `/static`, forwards everything else to `web`. **It does not serve `media/`.** |

Volumes: `pgdata`, `media_data`, `static_data`, `caddy_data`, `caddy_config`.

### 2. What goes to Git and what does not

| In Git | NOT in Git (and why) |
|---|---|
| Code, `templades/`, `migrations/`, `requirements.txt` (pinned) | `.env`, `.env.tunnel`, `.env.docker-test`: contain secrets |
| `Dockerfile`, `.dockerignore`, `Caddyfile`, `docker-compose.yml` | `docker-compose.local.yml`, `docker-compose.tunnel.yml`, `Dockerfile.local`: settings for one specific laptop |
| `.env.example` (fake values) | `wheels/`: downloaded packages, only for networks that block pip |
| `.gitignore` | `media/` (includes `Plantilla.xlsx`), `venv/`, `staticfiles/`: data or regenerable files |

Rule: **never** commit a real `.env` or serve `media/` publicly.

### 3. Environment variables

All 13 variables are listed in `.env.example`:

`DJANGO_SETTINGS_MODULE`, `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `USE_HTTPS`, `HSTS_SECONDS`, `LOG_LEVEL`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DATABASE_URL`, `MEDIA_ROOT`, `DOMAIN`.

Important: the password inside `DATABASE_URL` **must equal** `POSTGRES_PASSWORD`. Postgres stores the password only when it first creates the volume; if you change the `.env` later, change it in the database too (see "Common problems").

Generate values (PowerShell):

```powershell
# SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(50))"
# POSTGRES_PASSWORD (24 alphanumeric characters, safe inside a URL)
-join ((48..57)+(65..90)+(97..122) | Get-Random -Count 24 | ForEach-Object {[char]$_})
```

### 4. First setup

**Option A: server with a domain and HTTPS (Ubuntu / VPS)**

1. Install Docker Engine and the Compose plugin. Open ports 80 and 443. Create a DNS `A` record pointing the domain to the server IP.
2. `git clone` and `git checkout deploy_docker`.
3. `cp .env.example .env` and fill it in. With a domain: `DOMAIN=your-domain.com`, `ALLOWED_HOSTS=your-domain.com`, `CSRF_TRUSTED_ORIGINS=https://your-domain.com`, `USE_HTTPS=True`.
4. `docker compose up -d --build`
5. `docker compose exec web python manage.py createsuperuser`
6. Copy the template: `docker compose cp media/Plantilla.xlsx web:/app/media/Plantilla.xlsx`

**Option B: laptop + Cloudflare tunnel (no domain, free, for testing)**

The laptop needs no public IP and no router ports. The tunnel goes out from your machine to Cloudflare.

1. Create `.env.tunnel` (ignored by Git) with these values and your own secrets:

```
DJANGO_SETTINGS_MODULE=test_management.settings.prod
SECRET_KEY=<generated>
ALLOWED_HOSTS=.trycloudflare.com,localhost,127.0.0.1
CSRF_TRUSTED_ORIGINS=https://*.trycloudflare.com,http://localhost
USE_HTTPS=False
HSTS_SECONDS=0
LOG_LEVEL=INFO
POSTGRES_DB=testmgmt
POSTGRES_USER=testmgmt
POSTGRES_PASSWORD=<generated>
DATABASE_URL=postgres://testmgmt:<same password>@db:5432/testmgmt
MEDIA_ROOT=/app/media
DOMAIN=:80
```

2. Create `docker-compose.tunnel.yml` (ignored by Git). It makes Caddy listen only on the laptop itself:

```yaml
services:
  web:
    env_file: !override [.env.tunnel]
  caddy:
    ports: !override ["127.0.0.1:80:80"]
```

3. Download `cloudflared.exe` (Cloudflare) and keep it outside the project.

### 5. Daily use (laptop + tunnel)

Open Docker Desktop. Window 1, in the project folder:

```powershell
function dc { docker compose -p tm --env-file .env.tunnel -f docker-compose.yml -f docker-compose.tunnel.yml @args }
dc up -d
dc ps
```

Window 2 (keep it open):

```powershell
& "PATH\cloudflared.exe" tunnel --url http://localhost:80
```

Copy the `https://xxxx.trycloudflare.com` URL and share it. **It changes every time the tunnel restarts.**

To stop: `Ctrl + C` in the tunnel window, then:

```powershell
dc down
```

**Never use `dc down -v`: it deletes the database.**

| What | Command |
|---|---|
| Status | `dc ps` |
| Logs | `dc logs web --tail 30` |
| Restart the app | `dc restart web` (does not re-read `.env`; use `dc up -d web` for that) |
| Create superuser | `dc exec web python manage.py createsuperuser` |

The laptop must stay on, online and awake (`powercfg /change standby-timeout-ac 0`). If it sleeps or powers off the site goes down; data is not lost.

### 6. Backup and restore

```powershell
dc exec -T db sh -c "pg_dump -U testmgmt -Fc testmgmt > /tmp/backup.dump"
docker cp tm-db-1:/tmp/backup.dump "$env:USERPROFILE\Documents\backup.dump"
```

Restore (replaces current data):

```powershell
docker cp "$env:USERPROFILE\Documents\backup.dump" tm-db-1:/tmp/backup.dump
dc exec -T db pg_restore -U testmgmt -d testmgmt --clean --if-exists /tmp/backup.dump
```

Files in `media/` (the template) are not part of that backup: keep `Plantilla.xlsx` somewhere else.

### 7. Changing the Excel template

Edit `media/Plantilla.xlsx` locally and copy it again:

```powershell
dc cp media/Plantilla.xlsx web:/app/media/Plantilla.xlsx
```

The code writes to fixed cells (title A2, status C10, tables from row 12, history rows 23-27, channels rows 33-37). If you change the template layout, the code must change too.

### 8. Updating the app

```powershell
git pull
dc up -d --build
```

Migrations are applied automatically when `web` starts.

### 9. Common problems

| Symptom | Cause and fix |
|---|---|
| `failed to connect to the docker API` | Docker Desktop is closed. Open it and wait for "Engine running". |
| `password authentication failed for user "testmgmt"` | The database password does not match `.env`. Use the same password in `POSTGRES_PASSWORD` and `DATABASE_URL`, then align the database: `"ALTER USER testmgmt PASSWORD :'pw';" \| dc exec -T db psql -U testmgmt -d testmgmt -v pw="<password>"`, then `dc up -d web`. No data is deleted. |
| `DisallowedHost` or CSRF error | Check `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` in the `.env`. |
| `pip` hangs inside `docker build` | A network or antivirus interferes with Docker traffic. Workaround: download the packages from Windows with `pip download -r requirements.txt -d wheels --platform manylinux2014_x86_64 --platform manylinux_2_28_x86_64 --python-version 3.13 --implementation cp --only-binary=:all:` and install them with `pip install --no-index --find-links` in a `Dockerfile.local` (ignored by Git). |
| `docker pull` fails with `context deadline exceeded` | `docker pull mirror.gcr.io/library/caddy:2` then `docker tag mirror.gcr.io/library/caddy:2 caddy:2`. |

### 10. Security and limits

- Confirm with the company that hosting the data outside its network is allowed. Until there is permission, use test data only.
- Do not share the tunnel token or commit any `.env`.
- The Cloudflare quick tunnel has no uptime guarantee, changes URL on every start and limits requests to 100 MB.
- A stable URL needs a domain and a named tunnel, or a server with a public IP.