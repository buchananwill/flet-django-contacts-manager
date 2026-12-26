import os
from pathlib import Path

from dotenv import load_dotenv

# Loaded here because manage.py and the test run both reach the project through this module.
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.environ["DJANGO_DEBUG"].lower() == "true"
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
# Django applies ALLOWED_HOSTS only when something reads the host, as this does on every request.
MIDDLEWARE = ["django.middleware.common.CommonMiddleware"]

INSTALLED_APPS = ["contacts"]
ROOT_URLCONF = "config.urls"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": os.environ["DATABASE_HOST"],
        "PORT": os.environ["DATABASE_PORT"],
        "NAME": os.environ["DATABASE_NAME"],
        "USER": os.environ["DATABASE_USER"],
        "PASSWORD": os.environ["DATABASE_PASSWORD"],
    }
}

TIME_ZONE = "UTC"
