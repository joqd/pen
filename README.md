# Pen

Pen is a headless e-commerce backend built with Django and Django REST Framework. It exposes a JSON API for a separate frontend, a customized Django admin for store operations, and asynchronous background jobs for order expiry, cart cleanup, and exchange-rate updates.

The repository contains only the backend. The frontend is a separate application; its origin is configured through `DJANGO_FRONTEND_ORIGINS`, and payment callbacks redirect to routes under `FRONTEND_BASE_URL`.

## Main features

- Phone-based authentication with one-time passwords sent through SMS.ir, session-based login, and CSRF protection.
- Product catalog with categories, collections, sizes, variants, images, audio, and moderated reviews.
- Guest and authenticated carts, wishlist, and guest-cart merging after login.
- Checkout with stock reservation, order expiry, editable pending orders, and order history keyed by public order tokens.
- Payment gateway adapters for Zarinpal, Zibal, Aqaye Pardakht, Digipay, and TorobPay.
- USD-denominated variant pricing converted to local currency using the latest USD exchange rate.
- Blog with Markdown rendering and HTML sanitization, moderated post reviews, customer gallery, SEO meta tags, JSON-LD schemas, and sitemap endpoints.
- A Torob product-feed endpoint, plus bot-token-protected product, post, size, and meta-tag ingestion endpoints.
- Local or S3-compatible media storage, WhiteNoise static serving, Celery workers with Redis, and an Unfold-based admin.

## Technology stack

| Area | Technology |
| --- | --- |
| Language / runtime | Python 3.13 |
| Web framework | Django 6.0.7, Django REST Framework 3.17.1 |
| API schema | drf-spectacular with sidecar assets |
| Admin | django-unfold, django-unfold-markdown |
| Authentication | Django sessions, DRF `SessionAuthentication`, CSRF cookies |
| Database | SQLite by default; PostgreSQL via `DB_ENGINE=postgresql` |
| Async tasks | Celery with Redis as broker and result backend |
| Static files | WhiteNoise compressed manifest storage |
| Media | Local filesystem or S3-compatible storage via `django-storages` / `boto3` |
| Images | Pillow |
| SMS | `smsir-python` |
| Payments | `zarinpal-py-sdk`, HTTP integrations for Zibal, Aqaye Pardakht, Digipay, and TorobPay |
| Tokens | PyJWT (Torob feed token verification) |
| Tooling | `uv`, `ruff`, Taskfile, Docker, Gunicorn |

## Repository layout

```text
.
├── apps/
│   ├── accounts/     Users, OTP authentication, addresses, provinces/cities
│   ├── api/          Root API URL aggregation and OpenAPI schema routes
│   ├── blog/         Posts, post media, Markdown rendering, bot post endpoints
│   ├── catalog/      Products, variants, sizes, categories, collections, reviews,
│   │                 audio, pricing, Torob feed
│   ├── core/         Footer badges, exchange rates, exchange-rate tasks
│   ├── gallery/      Public customer gallery
│   ├── orders/       Carts, wishlist, orders, payment transactions, checkout,
│   │                 admin actions, cleanup and expiry tasks
│   ├── payments/     Gateway adapter contract, registry, provider adapters,
│   │                 Digipay client
│   └── seo/          Meta tags, JSON-LD schema builders, sitemap endpoints
├── program/          Django project settings, URLs, Celery app, WSGI/ASGI
├── assets/locations/ Province and city JSON fixtures
├── locale/           Persian translation catalog
├── scripts/          Torob response validation utility
├── static/           Source static files
├── media/            Local media root in development
├── compose.yml       Web, PostgreSQL, Redis, Celery worker, Celery beat
├── dockerfile        Container image definition (see Docker note below)
├── entrypoint.sh     Runs migrations, collectstatic, compilemessages for web
├── Caddyfile         Reference reverse-proxy configuration
├── nginx.conf        Reference reverse-proxy configuration
├── taskfile.yml      Development task shortcuts
├── pyproject.toml    Dependencies and ruff configuration
└── uv.lock           Locked dependency graph
```

## Prerequisites

- Python 3.13 (`.python-version` pins 3.13).
- [`uv`](https://docs.astral.sh/uv/) for dependency management.
- `gettext` for `compilemessages` (the Docker image installs it).
- Redis for Celery workers and scheduled tasks.
- PostgreSQL only if `DB_ENGINE=postgresql`.
- Docker and Docker Compose for the containerized setup.

## Local setup

1. Create the environment file:

   ```bash
   cp .env.example .env
   ```

   Then edit `.env` and set at least `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_FRONTEND_ORIGINS`, and `FRONTEND_BASE_URL`. SMS, exchange-rate, and Torob ingestion features additionally require their respective credentials.

2. Install dependencies:

   ```bash
   uv sync
   ```

3. Apply database migrations:

   ```bash
   uv run python manage.py migrate
   ```

4. Import provinces and cities (optional but required for address selection):

   ```bash
   uv run python manage.py import_locations
   ```

   This reads `assets/locations/provinces.json` and `assets/locations/cities.json`.

5. Compile translations (requires `gettext`):

   ```bash
   uv run python manage.py compilemessages
   ```

6. Create an admin user. The custom user model uses `phone` as its login identifier:

   ```bash
   uv run python manage.py createsuperuser
   ```

7. Run the development server:

   ```bash
   uv run python manage.py runserver localhost:8000
   ```

   The admin is available at `http://localhost:8000/admin/`, Swagger UI at `/api/swagger/`, ReDoc at `/api/redoc/`, and the raw schema at `/api/schema/`.

By default the database is SQLite at `db.sqlite3`. To use PostgreSQL, set `DB_ENGINE=postgresql` and the `DB_*` variables.

## Environment configuration

The settings loader reads `.env` from the project root and sets only keys that are not already present in the process environment. Supported variables, grouped by purpose:

### Django

| Variable | Default / behavior |
| --- | --- |
| `DJANGO_SECRET_KEY` | Falls back to an insecure development key. Set explicitly outside development. |
| `DJANGO_DEBUG` | `True` by default; accepts `1/true/yes/on`. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated; defaults to `localhost,127.0.0.1`. |
| `DJANGO_TIME_ZONE` | Defaults to `Asia/Tehran`. |

### Frontend, CORS, CSRF, cookies

| Variable | Default / behavior |
| --- | --- |
| `DJANGO_FRONTEND_ORIGINS` | Comma-separated allowed origins; defaults to `http://localhost:3000`. Used for CORS and `CSRF_TRUSTED_ORIGINS`. |
| `DJANGO_COOKIE_DOMAIN` | Optional session/CSRF cookie domain for cross-subdomain deployments. |

Secure cookies are enabled automatically when `DJANGO_DEBUG` is false.

### Database

| Variable | Default / behavior |
| --- | --- |
| `DB_ENGINE` | `sqlite` or `postgresql`; defaults to `sqlite`. |
| `DB_NAME` | PostgreSQL database name. |
| `DB_USER` | PostgreSQL user. |
| `DB_PASSWORD` | PostgreSQL password. |
| `DB_HOST` | PostgreSQL host. |
| `DB_PORT` | PostgreSQL port. |
| `DB_CONN_MAX_AGE` | PostgreSQL connection max age in seconds; default `60`. |

### Redis / Celery

| Variable | Default / behavior |
| --- | --- |
| `REDIS_URL` | Base Redis URL; defaults to `redis://localhost:6379`. Celery uses database `0` as broker and database `1` as result backend. |

### SMS / OTP

| Variable | Default / behavior |
| --- | --- |
| `SMS_IR_API_KEY` | SMS.ir API key. |
| `SMS_TEMPLATE_ID` | SMS.ir verification template ID. |
| `SMS_IR_LINE_NUMBER` | Loaded into settings but not used by the current SMS service. |

### Payments and checkout

| Variable | Default / behavior |
| --- | --- |
| `FRONTEND_BASE_URL` | Base URL used when redirecting the browser back to the frontend after payment. |
| `CHECKOUT_CALLBACK_BASE_URL` | Loaded into settings but not used by the current payment flow; the callback URL is built from the incoming request. |
| `CHECKOUT_EXPIRE_MINUTES` | Present in `.env.example`, but the checkout service currently reads `settings.CHECKOUT_EXPIRE_MINUTES`, which is hard-coded to `15` in `program/settings.py`. |

Payment gateway credentials are **not** environment variables. They are stored per gateway in the `Gateway.credentials` JSON field and edited in the admin.

### SEO and Torob

| Variable | Default / behavior |
| --- | --- |
| `SITE_URL` | Public site base URL. Required for JSON-LD schema output and the Torob feed. |
| `SITE_NAME` | Organization/site name used in SEO schemas. |
| `SEO_PRICE_CURRENCY` | Price currency label in schemas; `.env.example` uses `IRT`. |
| `SEO_SOCIAL_LINKS` | Comma-separated social profile URLs. |
| `TOROB_MEDIA_BASE_URL` | Loaded into settings but not used by the current Torob feed; media URLs are derived from the request host. |

### Exchange rates

| Variable | Default / behavior |
| --- | --- |
| `NETARZ_TOKEN` | Bearer token for the Netarz USD exchange-rate API. |

### Storage / deployment

| Variable | Default / behavior |
| --- | --- |
| `PARSPACK_BUCKET_NAME` | Enables S3-compatible storage when set. |
| `PARSPACK_ACCESS_KEY` | S3 access key. |
| `PARSPACK_SECRET_KEY` | S3 secret key. |
| `PARSPACK_ENDPOINT_URL` | S3-compatible endpoint. |
| `PARSPACK_REGION` | Defaults to `ir`. |
| `PARSPACK_MEDIA_PREFIX` | Object-key prefix; defaults to `media`. |
| `HOST_PORT` | Host port published by Docker Compose; default `8000`. |

`BOT_API_TOKEN` is supported by the settings and required by bot endpoints, but is not listed in `.env.example`. The same applies to the `PARSPACK_*` variables.

## Running background tasks

Celery uses `program.celery` and discovers `tasks.py` in installed apps. With Redis running:

```bash
uv run celery -A program worker --loglevel=info
uv run celery -A program beat --loglevel=info
```

For development convenience, a single worker with embedded beat can be used:

```bash
uv run celery -A program worker --beat --loglevel=info
```

The configured schedule is:

| Task | Schedule |
| --- | --- |
| `apps.orders.tasks.expire_pending_orders` | Every 10 seconds |
| `apps.orders.tasks.cleanup_stale_guest_carts` | Daily at 03:00 |
| `apps.orders.tasks.purge_old_orders` | Daily at 03:30 |
| `apps.core.tasks.delete_old_exchange_rates` | Daily at 04:00 |
| `apps.core.tasks.update_usd_exchange_rate` | Every 10 minutes |

## Docker

```bash
docker compose up --build
```

Compose defines `web`, `redis`, `celery-worker`, `celery-beat`, and `postgres`. The web entrypoint runs `migrate`, `collectstatic`, and `compilemessages` before starting Gunicorn.

Note: `compose.yml` references `dockerfile: Dockerfile`, while the repository file is named `dockerfile` (lowercase). On case-sensitive filesystems the build will fail unless the file is renamed or the Compose reference is adjusted.

## API documentation

- Swagger UI: `/api/swagger/`
- ReDoc: `/api/redoc/`
- OpenAPI schema: `/api/schema/`
- Admin: `/admin/`

Public catalog, blog, gallery, SEO, footer-badge, cart, and payment-callback endpoints are accessible without login. Orders, wishlist, addresses, profile, and gateway listing require an authenticated session.

## Important development commands

The project includes a Taskfile:

| Command | Purpose |
| --- | --- |
| `task run` | Run the development server plus Celery worker/beat. |
| `task dev-server` | Run `uv run python manage.py runserver localhost:8000`. |
| `task celery-worker` | Run a Celery worker. |
| `task celery-beat` | Run Celery beat. |
| `task celery-dev` | Run a Celery worker with embedded beat. |
| `task flower` | Run Flower on port 5555. The `flower` package is not declared in `pyproject.toml`, so it must be installed separately. |
| `task lint` | Run `uv run ruff check .`. |
| `task format` | Run `uv run ruff format .`. |
| `task fix` | Run `ruff check --fix` followed by `ruff format`. |
| `task export-deps` | Export locked dependencies to `requirements.txt`. |

Additional management commands:

```bash
uv run python manage.py migrate
uv run python manage.py import_locations
uv run python manage.py sync_media --direction both --dry-run
uv run python manage.py sync_media --direction both
uv run python manage.py collectstatic --noinput
uv run python manage.py compilemessages
```

`sync_media` performs a two-way sync between `MEDIA_ROOT` and the configured default storage; it is useful when moving between local files and S3.

## Tests and linting

There is currently no automated test suite in the repository (no `tests/`, `test_*.py`, `conftest.py`, or pytest configuration). Django's test runner can still be invoked with:

```bash
uv run python manage.py test
```

It currently discovers no tests. Linting and formatting are handled by ruff:

```bash
task lint
task format
```

## License

No license is specified in the repository.
