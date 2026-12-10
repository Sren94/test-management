from .base import *  
from .base import env

DEBUG = False
SECRET_KEY = env("SECRET_KEY")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS")

DATABASES = {"default": env.db("DATABASE_URL")}

# Uploaded files: in production they live outside the code (a Docker volume, for example), so
# the folder is required. Django does not serve them here (DEBUG is False): the web server does.
MEDIA_ROOT = Path(env("MEDIA_ROOT"))