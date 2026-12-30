"""Configuración del proyecto Ticketera DAI (Departamento de TI)."""
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(DEBUG=(bool, False))
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

INSTALLED_APPS = [
    "jazzmin",  # debe ir antes de django.contrib.admin
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django_extensions",
    # Apps del proyecto (carpeta apps/)
    "apps.parametros",
    "apps.trabajadores",
    "apps.tickets",
    "apps.tareas",
    "apps.archivos",
    "apps.frontend",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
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

# --- Base de datos: MySQL (local o en el NAS, se define solo por .env) ---
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': env('DB_NAME', default='dai_tickets'),
        'USER': env('DB_USER', default='root'),
        'PASSWORD': env('DB_PASSWORD', default='root1234'),
        'HOST': env('DB_HOST', default='127.0.0.1'),
        'PORT': env('DB_PORT', default='3306'),
        'OPTIONS': {'charset': 'utf8mb4'},
        # Sin esto, Django abre y cierra una conexión TCP nueva en cada query.
        # En Windows los sockets cerrados quedan ~2 min en TIME_WAIT y con uso
        # activo del admin se acumulan miles hasta agotar el rango de puertos,
        # lo que produce el "Can't connect to MySQL server... timed out".
        'CONN_MAX_AGE': 60,
        'CONN_HEALTH_CHECKS': True,
    }
}

# Contraseña de exactamente 9 dígitos (reemplaza los validadores por defecto,
# que rechazan contraseñas solo numéricas). El usuario de ingreso es el RUT de 9 dígitos.
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "apps.trabajadores.validators.NueveDigitosValidator"},
]

LANGUAGE_CODE = "es-cl"
TIME_ZONE = env("TIME_ZONE", default="America/Santiago")
USE_I18N = True
USE_TZ = True  # Clave para reportes por periodo consistentes

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- HTTPS (puerto 443) ---
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "file": {"class": "logging.FileHandler", "filename": BASE_DIR / "logs" / "ticketera.log", "encoding": "utf-8"},
        "console": {"class": "logging.StreamHandler"},
    },
    "root": {"handlers": ["console", "file"], "level": "INFO"},
}

# --- Archivos adjuntos de tickets ---
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# --- Jazzmin (tema del admin) ---
JAZZMIN_SETTINGS = {
    "site_title": "Ticketera DAI",
    "site_header": "Ticketera DAI",
    "site_brand": "Ticketera DAI",
    "welcome_sign": "Sistema de tickets del Departamento de TI",
    "copyright": "Departamento de TI",
    "search_model": ["tickets.Ticket", "trabajadores.Trabajador"],
    "show_ui_builder": False,
    "navigation_expanded": True,
    "order_with_respect_to": [
        "tickets", "tickets.ticket", "tickets.historialticket", "tickets.adjuntoticket",
        "trabajadores", "parametros",
    ],
    "topmenu_links": [
        {"name": "Inicio", "url": "admin:index", "permissions": ["auth.view_user"]},
        {"name": "Tickets", "model": "tickets.Ticket"},
    ],
    "icons": {
        "auth": "fas fa-users-cog",
        "auth.user": "fas fa-user",
        "auth.group": "fas fa-users",
        "tickets": "fas fa-ticket-alt",
        "tickets.ticket": "fas fa-ticket-alt",
        "tickets.historialticket": "fas fa-history",
        "tickets.adjuntoticket": "fas fa-paperclip",
        "trabajadores": "fas fa-id-badge",
        "trabajadores.trabajador": "fas fa-user-tie",
        "parametros": "fas fa-sliders-h",
        "parametros.seccion": "fas fa-sitemap",
        "parametros.unidad": "fas fa-building",
        "parametros.entidad": "fas fa-coins",
        "parametros.estadoticket": "fas fa-palette",
        "parametros.categoriaticket": "fas fa-tags",
        "parametros.modulo": "fas fa-cubes",
    },
    "default_icon_parents": "fas fa-folder",
    "default_icon_children": "fas fa-circle",
    "related_modal_active": True,
    "changeform_format": "horizontal_tabs",
    "changeform_format_overrides": {"auth.user": "collapsible", "auth.group": "vertical_tabs"},
}

JAZZMIN_UI_TWEAKS = {
    "theme": "flatly",
    "dark_mode_theme": "darkly",
}

# Necesario para los modales de "agregar relacionado" de Jazzmin.
X_FRAME_OPTIONS = "SAMEORIGIN"

# --- Autenticación del frontend ---
LOGIN_URL = "frontend:login"
LOGIN_REDIRECT_URL = "frontend:bandeja"
LOGOUT_REDIRECT_URL = "frontend:login"
