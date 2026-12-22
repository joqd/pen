import os
from pathlib import Path

from celery.schedules import crontab
from django.templatetags.static import static
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _

BASE_DIR = Path(__file__).resolve().parent.parent


def load_env_file(path: Path) -> None:
    if not path.exists():
        return

    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue

        key, value = line.split('=', 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.lower() in {'1', 'true', 'yes', 'on'}


def env_list(name: str, default: list[str] | None = None) -> list[str]:
    value = os.environ.get(name)
    if not value:
        return default or []
    return [item.strip() for item in value.split(',') if item.strip()]


load_env_file(BASE_DIR / '.env')

SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', 'django-insecure-change-me')
DEBUG = env_bool('DJANGO_DEBUG', True)

# ---------------------------------------------------------------------------
# Single switch: everything below derives from DEBUG + these two env-driven
# lists. Nothing else needs to change between dev and prod.
# ---------------------------------------------------------------------------
ALLOWED_HOSTS = env_list('DJANGO_ALLOWED_HOSTS', ['localhost', '127.0.0.1'])

# The exact origin(s) of your Next.js frontend, comma-separated.
#   dev:  http://localhost:3000
#   prod: https://yourapp.com,https://www.yourapp.com
FRONTEND_ORIGINS = env_list('DJANGO_FRONTEND_ORIGINS', ['http://localhost:3000'])

# ---------------------------------------------------------------------------
# CORS (django-cors-headers)
# ---------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = FRONTEND_ORIGINS
CORS_ALLOW_CREDENTIALS = True  # required so the session cookie is sent/accepted cross-port/cross-domain

# ---------------------------------------------------------------------------
# CSRF / Session cookies
# ---------------------------------------------------------------------------
# Needed because the frontend's origin always differs from the backend's own
# host:port, even in dev (different port = different origin).
CSRF_TRUSTED_ORIGINS = FRONTEND_ORIGINS

# Must be False so the frontend's JS can read the csrftoken cookie and echo
# it back as the X-CSRFToken header.
CSRF_COOKIE_HTTPONLY = False

# "Lax" is correct as long as frontend and backend are same-site — same
# registrable domain, e.g. both on "localhost" in dev (any ports), or
# app.yourapp.com + api.yourapp.com in prod. Keep frontend/backend on a
# shared parent domain and this never needs to change.
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'

# Secure cookies require HTTPS — automatically on in prod, off in dev.
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

# If frontend and API sit on different subdomains of the same parent domain
# in prod (app.yourapp.com + api.yourapp.com), set this so cookies set by the
# API are readable on the frontend's subdomain too:
SESSION_COOKIE_DOMAIN = os.environ.get('DJANGO_COOKIE_DOMAIN') or None
CSRF_COOKIE_DOMAIN = SESSION_COOKIE_DOMAIN

# Only relevant once the backend sits behind a reverse proxy (nginx, etc.) in
# prod, so Django knows the original request was HTTPS:
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    USE_X_FORWARDED_HOST = True

ORDER_PAYMENT_TIMEOUT_MINUTES = 15
PENDING_TRANSACTION_TIMEOUT_MINUTES = 20

# Seo settings
SITE_URL = os.environ.get('SITE_URL') or None

TOROB_MEDIA_BASE_URL = os.environ.get('TOROB_MEDIA_BASE_URL') or None

SITE_NAME = os.environ.get('SITE_NAME') or None

SEO_PRICE_CURRENCY = os.environ.get('SEO_PRICE_CURRENCY') or None

SEO_SOCIAL_LINKS = env_list('SEO_SOCIAL_LINKS', [])

BOT_API_TOKEN = os.environ.get('BOT_API_TOKEN', '')

# Exchange rate settings
NETARZ_TOKEN = os.environ.get('NETARZ_TOKEN') or None

INSTALLED_APPS = [
    'unfold',
    'unfold.contrib.filters',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.sitemaps',
    'django.contrib.staticfiles',
    # 3rd party
    'drf_spectacular',
    'drf_spectacular_sidecar',
    'corsheaders',
    'django_filters',
    'unfold_markdown',
    'django_cleanup.apps.CleanupConfig',
    # my own
    'apps.accounts',
    'apps.catalog',
    'apps.orders',
    'apps.gallery',
    'apps.blog',
    'apps.seo',
    'apps.core',
    'apps.payments',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.locale.LocaleMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'program.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'program.wsgi.application'

DB_ENGINE = os.environ.get('DB_ENGINE', 'sqlite')
if DB_ENGINE == 'postgresql':
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.environ.get('DB_NAME', 'program'),
            'USER': os.environ.get('DB_USER', 'program'),
            'PASSWORD': os.environ.get('DB_PASSWORD', ''),
            'HOST': os.environ.get('DB_HOST', '127.0.0.1'),
            'PORT': os.environ.get('DB_PORT', '5432'),
            'CONN_MAX_AGE': int(os.environ.get('DB_CONN_MAX_AGE', '60')),
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

TAILWIND_APP_NAME = 'apps.theme'

AUTH_USER_MODEL = 'accounts.User'

LANGUAGE_CODE = 'fa-ir'
LANGUAGES = [('fa', _('Persian'))]
CONTENT_LANGUAGES = [
    ('fa', 'فارسی'),
    ('en', 'انگلیسی'),
    ('ru', 'روسی'),
    ('ar', 'عربی'),
]
DEFAULT_CONTENT_LANGUAGE = 'fa'
TIME_ZONE = os.environ.get('DJANGO_TIME_ZONE', 'Asia/Tehran')
USE_I18N = True
USE_TZ = True
LOCALE_PATHS = [BASE_DIR / 'locale']

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

SMS_IR_API_KEY = os.environ.get('SMS_IR_API_KEY')
SMS_TEMPLATE_ID = os.environ.get('SMS_TEMPLATE_ID')
SMS_IR_LINE_NUMBER = os.environ.get('SMS_IR_LINE_NUMBER')

JQUERY_URL = True

UNFOLD = {
    'SITE_TITLE': _('admin panel'),
    'SITE_HEADER': _('shop management'),
    'SITE_SYMBOL': 'storefront',
    'SHOW_HISTORY': True,
    'SHOW_VIEW_ON_SITE': True,
    'STYLES': [
        lambda request: static('admin/css/custom.css'),
    ],
    'SIDEBAR': {
        'show_search': True,
        'show_all_applications': False,
        'navigation': [
            {
                'title': _('users and permissions'),
                'items': [
                    {
                        'title': _('users'),
                        'icon': 'person',
                        'link': reverse_lazy('admin:accounts_user_changelist'),
                    },
                    {
                        'title': _('addresses'),
                        'icon': 'location_on',
                        'link': reverse_lazy('admin:accounts_address_changelist'),
                    },
                ],
            },
            {
                'title': _('catalog'),
                'items': [
                    {
                        'title': _('products'),
                        'icon': 'inventory_2',
                        'link': reverse_lazy('admin:catalog_product_changelist'),
                    },
                    {
                        'title': _('collections'),
                        'icon': 'category',
                        'link': reverse_lazy('admin:catalog_collection_changelist'),
                    },
                    {
                        'title': _('categories'),
                        'icon': 'label',
                        'link': reverse_lazy('admin:catalog_category_changelist'),
                    },
                    {
                        'title': _('reviews'),
                        'icon': 'comment',
                        'link': reverse_lazy('admin:catalog_review_changelist'),
                    },
                    {
                        'title': _('sizes'),
                        'icon': 'fullscreen',
                        'link': reverse_lazy('admin:catalog_productsize_changelist'),
                    },
                ],
            },
            {
                'title': _('Cart and orders'),
                'items': [
                    {
                        'title': _('gateways'),
                        'icon': 'paid',
                        'link': reverse_lazy('admin:orders_gateway_changelist'),
                    },
                    {
                        'title': _('cart'),
                        'icon': 'shopping_cart',
                        'link': reverse_lazy('admin:orders_cart_changelist'),
                    },
                    {
                        'title': _('orders'),
                        'icon': 'receipt_long',
                        'link': reverse_lazy('admin:orders_order_changelist'),
                    },
                    {
                        'title': _('payments'),
                        'icon': 'payment',
                        'link': reverse_lazy('admin:orders_paymenttransaction_changelist'),
                    },
                ],
            },
            {
                'title': _('Content'),
                'items': [
                    {
                        'title': _('posts'),
                        'icon': 'post',
                        'link': reverse_lazy('admin:blog_post_changelist'),
                    },
                    {
                        'title': _('gallery'),
                        'icon': 'photo_library',
                        'link': reverse_lazy('admin:gallery_customergallery_changelist'),
                    },
                ],
            },
            {
                'title': _('Site Settings'),
                'items': [
                    {
                        'title': _('footer badges'),
                        'icon': 'badge',
                        'link': reverse_lazy('admin:core_footerbadge_changelist'),
                    },
                    {
                        'title': _('exchange rate'),
                        'icon': 'currency_exchange',
                        'link': reverse_lazy('admin:core_exchangerate_changelist'),
                    },
                ],
            },
        ],
    },
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_SCHEMA_CLASS': 'apps.core.schema.ContentLanguageAutoSchema',
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 10,
    'DEFAULT_THROTTLE_CLASSES': [],
    'DEFAULT_THROTTLE_RATES': {
        'otp_request': '3/min',
        'otp_resend': '1/min',
        'otp_request_ip': '10/min',
    },
}

SPECTACULAR_SETTINGS = {
    'SWAGGER_UI_DIST': 'SIDECAR',
    'SWAGGER_UI_FAVICON_HREF': 'SIDECAR',
    'REDOC_DIST': 'SIDECAR',
    'TITLE': 'PEN API',
    'VERSION': '1.0.0',
    'DESCRIPTION': 'Backend API powering online stores.',
    'ENUM_NAME_OVERRIDES': {
        'ProductStatusEnum': 'apps.catalog.models.product_model.ProductStatus',
        'ReviewStatusEnum': 'apps.catalog.models.review_model.ReviewStatus',
        'PostStatusEnum': 'apps.blog.models.post_model.Post.Status',
        'OrderStatusEnum': 'apps.orders.models.order_model.Order.Status',
        'PaymentStatusEnum': 'apps.orders.models.transaction_model.PaymentTransaction.Status',
    },
}

PARSPACK_BUCKET_NAME = os.environ.get('PARSPACK_BUCKET_NAME')

if PARSPACK_BUCKET_NAME:
    STORAGES = {
        'default': {
            'BACKEND': 'storages.backends.s3.S3Storage',
            'OPTIONS': {
                'access_key': os.environ.get('PARSPACK_ACCESS_KEY'),
                'secret_key': os.environ.get('PARSPACK_SECRET_KEY'),
                'bucket_name': PARSPACK_BUCKET_NAME,
                'endpoint_url': os.environ.get('PARSPACK_ENDPOINT_URL'),
                'region_name': os.environ.get('PARSPACK_REGION', 'ir'),
                'addressing_style': 'path',
                'signature_version': 's3v4',
                'default_acl': 'public-read',
                'file_overwrite': False,
                'location': os.environ.get('PARSPACK_MEDIA_PREFIX', 'media'),
            },
        },
        'staticfiles': {
            'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
        },
    }
else:
    STORAGES = {
        'default': {
            'BACKEND': 'django.core.files.storage.FileSystemStorage',
        },
        'staticfiles': {
            'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
        },
    }


CHECKOUT_CALLBACK_BASE_URL = os.environ.get(
    'CHECKOUT_CALLBACK_BASE_URL'
)  # your Django domain, e.g. https://api.example.com
FRONTEND_BASE_URL = os.environ.get('FRONTEND_BASE_URL')  # https://example.com (NextJS)
CHECKOUT_EXPIRE_MINUTES = 15

CELERY_BEAT_SCHEDULE = {
    'expire-pending-orders': {
        'task': 'apps.orders.tasks.expire_pending_orders',
        'schedule': 10.0,
    },
    'cleanup-stale-guest-carts': {
        'task': 'apps.orders.tasks.cleanup_stale_guest_carts',
        'schedule': crontab(hour=3, minute=0),
    },
    'purge-old-orders': {
        'task': 'apps.orders.tasks.purge_old_orders',
        'schedule': crontab(hour=3, minute=30),
    },
    'delete-old-exchange-rates': {
        'task': 'apps.core.tasks.delete_old_exchange_rates',
        'schedule': crontab(hour=4, minute=0),
    },
    'update-usd-exchange-rate': {
        'task': 'apps.core.tasks.update_usd_exchange_rate',
        'schedule': crontab(minute='*/10'),
    },
}


# Single source of truth for the redis connection - broker and result
# backend just pick different DB indexes off of it, so there's only one
# host/port/password to change between environments instead of three.
REDIS_URL = os.environ.get('REDIS_URL', 'redis://localhost:6379')

CELERY_BROKER_URL = f'{REDIS_URL}/0'
CELERY_RESULT_BACKEND = f'{REDIS_URL}/1'

CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE  # keep in sync with Django's TIME_ZONE
CELERY_ENABLE_UTC = True

CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 5 * 60  # hard kill a task after 5 min
CELERY_TASK_SOFT_TIME_LIMIT = 4 * 60  # raise SoftTimeLimitExceeded first

# Don't let a worker grab more tasks than it can act on right now, and only
# ack a task once it's actually finished - if a worker dies mid-task
# (deploy, OOM, ...), the task goes back on the queue instead of being
# silently lost. Safe here because expire_pending_orders is idempotent.
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_ACKS_LATE = True

# Celery 6 will require this explicitly; setting it now avoids a startup
# warning and means the worker retries connecting to redis instead of
# crashing if redis isn't up yet (e.g. compose still starting it).
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
