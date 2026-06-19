"""
Configuración principal del proyecto "Sistema de Fichaje".

Variables sensibles (SECRET_KEY, credenciales de BBDD, SMTP, Google
Calendar) se leen desde un archivo .env mediante python-decouple.
Copia .env.example a .env y rellena los valores antes de desplegar.
"""

from datetime import timedelta
from pathlib import Path

from decouple import Csv, UndefinedValueError, config

BASE_DIR = Path(__file__).resolve().parent.parent

# --------------------------------------------------------------------
# Modo setup: activo cuando no hay .env con SECRET_KEY configurada.
# El middleware setup.middleware.SetupMiddleware redirige todo a /setup/
# hasta que el wizard complete la instalación y Gunicorn se recargue.
# --------------------------------------------------------------------
try:
    SECRET_KEY = config("DJANGO_SECRET_KEY")
    SETUP_MODE = False
except UndefinedValueError:
    SECRET_KEY = "setup-mode-placeholder-insecure-do-not-use-in-production"
    SETUP_MODE = True

# --------------------------------------------------------------------
# Seguridad
# --------------------------------------------------------------------
DEBUG = True if SETUP_MODE else config("DJANGO_DEBUG", default=False, cast=bool)
ALLOWED_HOSTS = ["*"] if SETUP_MODE else config("DJANGO_ALLOWED_HOSTS", default="localhost,127.0.0.1", cast=Csv())

CSRF_TRUSTED_ORIGINS = [] if SETUP_MODE else config("CSRF_TRUSTED_ORIGINS", default="", cast=Csv())


# --------------------------------------------------------------------
# Aplicaciones instaladas
# --------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    # Terceros
    "rest_framework",
    "rest_framework_simplejwt",
    "corsheaders",
    "django_filters",

    # Wizard de instalacion (se desactiva solo tras configurar)
    "setup",

    # Apps propias
    "usuarios",
    "convenios",
    "calendario",
    "fichajes",
    "documentos",
    "material",
    "core",
]

AUTH_USER_MODEL = "usuarios.User"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Redirige a /setup/ mientras no este configurado (SETUP_MODE=True)
    "setup.middleware.SetupMiddleware",
    # WhiteNoise sirve los archivos estaticos (admin de Django, etc.)
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Auditoria: registra IP/usuario en peticiones de escritura sensibles
    "core.middleware.AuditoriaMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# --------------------------------------------------------------------
# Base de datos
# --------------------------------------------------------------------
DB_ENGINE = "sqlite" if SETUP_MODE else config("DB_ENGINE", default="postgresql")

if DB_ENGINE == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            # En modo setup usamos memoria (no necesita migrar nada)
            "NAME": ":memory:" if SETUP_MODE else config("DB_NAME", default=str(BASE_DIR / "db.sqlite3")),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": config("DB_NAME", default="fichaje"),
            "USER": config("DB_USER", default="fichaje"),
            "PASSWORD": config("DB_PASSWORD", default=""),
            "HOST": config("DB_HOST", default="db"),
            "PORT": config("DB_PORT", default="5432"),
        }
    }


# --------------------------------------------------------------------
# Validacion de contrasenas
# --------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# --------------------------------------------------------------------
# Internacionalizacion
# --------------------------------------------------------------------
LANGUAGE_CODE = "es-es"
TIME_ZONE = "Europe/Madrid"
USE_I18N = True
USE_TZ = True


# --------------------------------------------------------------------
# Archivos estaticos y media
# --------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# --------------------------------------------------------------------
# Django REST Framework + JWT
# --------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
    ),
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=8),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}


# --------------------------------------------------------------------
# CORS
# --------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = config("CORS_ALLOWED_ORIGINS", default="", cast=Csv())
CORS_ALLOW_CREDENTIALS = True


# --------------------------------------------------------------------
# Email
# --------------------------------------------------------------------
EMAIL_BACKEND = config(
    "EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend"
)
EMAIL_HOST = config("EMAIL_HOST", default="")
EMAIL_PORT = config("EMAIL_PORT", default=587, cast=int)
EMAIL_USE_TLS = config("EMAIL_USE_TLS", default=True, cast=bool)
EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="no-reply@fichaje.local")

FRONTEND_URL = config("FRONTEND_URL", default="http://localhost:5173")


# --------------------------------------------------------------------
# Celery
# --------------------------------------------------------------------
CELERY_BROKER_URL = config("CELERY_BROKER_URL", default="redis://redis:6379/0")
CELERY_RESULT_BACKEND = config("CELERY_RESULT_BACKEND", default="redis://redis:6379/0")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE


# --------------------------------------------------------------------
# Google Calendar (OAuth2)
# --------------------------------------------------------------------
GOOGLE_OAUTH_CLIENT_ID = config("GOOGLE_OAUTH_CLIENT_ID", default="")
GOOGLE_OAUTH_CLIENT_SECRET = config("GOOGLE_OAUTH_CLIENT_SECRET", default="")
GOOGLE_OAUTH_REDIRECT_URI = config("GOOGLE_OAUTH_REDIRECT_URI", default="")
