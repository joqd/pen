# Architecture

This document describes the implemented architecture of the Pen backend. It is derived from the source code, settings, URL configuration, models, services, tasks, and deployment files in this repository. The repository does not contain the frontend application.

## 1. System overview

Pen is a Django monolith that exposes a REST API and a server-rendered admin panel. A separate frontend consumes the API. Celery handles scheduled maintenance and data-refresh work, and several external services provide SMS delivery, exchange rates, payment processing, media storage, and the Torob product feed.

```mermaid
flowchart LR
    FE[Frontend SPA]
    STAFF[Staff browser]
    TOROB[Torob]
    BOT[Bot clients]

    PROXY[Reverse proxy: Caddy or nginx]
    WEB[Django + Gunicorn]
    ADMIN[Django admin / Unfold]
    DB[(SQLite or PostgreSQL)]
    REDIS[(Redis)]
    STORE[(Local media or S3)]
    WORKER[Celery worker]
    BEAT[Celery beat]

    SMS[SMS.ir]
    NETARZ[Netarz exchange-rate API]
    GATEWAYS[Payment gateways]

    FE -->|JSON + session cookie| PROXY
    STAFF --> PROXY
    TOROB -->|signed feed request| PROXY
    BOT -->|X-Bot-Token| PROXY
    PROXY --> WEB
    WEB --> ADMIN
    WEB --> DB
    WEB --> REDIS
    WEB --> STORE
    WEB --> SMS
    WEB --> NETARZ
    WEB --> GATEWAYS
    WORKER --> DB
    WORKER --> REDIS
    WORKER --> NETARZ
    BEAT --> REDIS
    REDIS --> WORKER
```

## 2. Runtime and deployment topology

- **Web process:** Gunicorn running `program.wsgi:application` with three workers, listening on `0.0.0.0:8000` in the container image.
- **Entrypoint:** `entrypoint.sh` runs `migrate`, `collectstatic`, and `compilemessages` only when the command is `gunicorn`. Celery containers reuse the same image but skip those steps.
- **Database:** SQLite (`db.sqlite3`) unless `DB_ENGINE=postgresql`, in which case PostgreSQL is used with `CONN_MAX_AGE`.
- **Celery:** `program.celery` reads `CELERY_*` settings. Redis is used as both broker and result backend, on database `0` and `1` respectively.
- **Celery scheduling:** Celery beat owns all schedules; the application does not enqueue tasks directly from HTTP views.
- **Reverse proxy:** `Caddyfile` and `nginx.conf` are reference configurations. Caddy serves the frontend at `starboy.ir`, proxies `/torob_api/*` to `https://api.starboy.ir/api/*` with a `308`, and proxies the API host to the Django port. nginx terminates TLS for `api.starboy.ir` and proxies to Django.
- **Static files:** WhiteNoise serves compressed, manifest-hashed static assets.
- **Media files:** Local filesystem storage by default; S3-compatible storage when `PARSPACK_BUCKET_NAME` is set.
- **Reverse-proxy trust:** when `DEBUG` is false, Django trusts `X-Forwarded-Proto` and `X-Forwarded-Host`. Secure cookies are enabled automatically in that mode.

### Request middleware order

The effective middleware order is:

1. `SecurityMiddleware`
2. `WhiteNoiseMiddleware`
3. `SessionMiddleware`
4. `LocaleMiddleware`
5. `CorsMiddleware`
6. `CommonMiddleware`
7. `CsrfViewMiddleware`
8. `AuthenticationMiddleware`
9. `MessageMiddleware`
10. `XFrameOptionsMiddleware`

Locale of the Django interface is fixed to Persian (`fa-ir`) with `Asia/Tehran` as the default time zone. This keeps the admin panel in Persian regardless of the customer-facing content language.

### Content localization

Customer-facing content languages are configured separately from Django's UI locale:

- `CONTENT_LANGUAGES` defines `fa` (Persian), `en` (English), `ru` (Russian), and `ar` (Arabic).
- `DEFAULT_CONTENT_LANGUAGE` is `fa`, used when `?lang=` is omitted.
- Read APIs select the content language with the explicit `lang` query parameter, e.g. `?lang=en`. Missing `lang` defaults to `fa`; an unsupported value returns `400`.
- Products, categories, and collections store their `title`, `short_description`, and `description` in per-language translation tables (`ProductTranslation`, `CategoryTranslation`, `CollectionTranslation`). Language-neutral fields such as `slug`, prices, images, relations, and publication flags remain on the base model.
- Localized text is resolved strictly in the requested language; there is no fallback to another language when a translation or field is missing. Product, category, and collection list/detail endpoints only return objects that have a non-empty title translation in the requested language, and category detail nested products follow the same rule.
- Blog posts are single-language: `Post.language` stores the post's own language, and the public post endpoints filter by the requested `lang` (a post is not returned outside its language). Blog sitemap, post category labels, and related products follow the requested language.
- Review nested product titles, JSON-LD, breadcrumbs, cart/wishlist product titles, MetaTag translations, and Torob feed text use the resolved requested language.
- `OrderItem.title` is a catalog snapshot captured at checkout and is not re-resolved by the `lang` query parameter.
- Content that is not part of the translation model scope (Audio, CustomerGallery, FooterBadge, and Gateway) is returned as stored and is language-neutral.

### Cache behavior

No shared Django cache backend is configured, so the default in-memory per-process cache is used. This affects:

- OTP throttle counters.
- The cached USD exchange rate used for product pricing.
- Cached payment-provider access tokens.

Throttle and pricing caches are therefore local to each web worker; Redis is used only by Celery in the current configuration.

## 3. Application responsibilities

| Application | Responsibility | Important modules |
| --- | --- | --- |
| `apps.accounts` | Custom phone-based user, OTP login, SMS delivery, addresses, provinces/cities, location import, media sync command | `models/user_model.py`, `models/address_model.py`, `services/otp_service.py`, `services/sms_service.py`, `views/*` |
| `apps.api` | Aggregates API URLs and exposes OpenAPI schema/docs | `urls.py` |
| `apps.catalog` | Products, variants, sizes, images, categories, collections, reviews, audio, pricing, product listing, Torob feed, bot product/size endpoints | `models/product_model.py`, `views/product_view.py`, `torob/*` |
| `apps.orders` | Carts, wishlist, orders, order line items, payment transactions, gateways, checkout services, admin actions, expiry/cleanup tasks | `services/checkout_service.py`, `services/payment_service.py`, `services/cart_service.py`, `tasks.py` |
| `apps.payments` | Gateway adapter contract, adapter registry, provider implementations, Digipay HTTP client | `adapters/base.py`, `adapters/registery.py`, `adapters/*.py`, `digipay/*` |
| `apps.blog` | Markdown posts, rendered/sanitized HTML, post media, related products, bot post endpoints | `models/post_model.py`, `views/post_view.py`, `views/post_create_view.py` |
| `apps.gallery` | Read-only public customer gallery | `models/gallery_model.py`, `views/gallery_view.py` |
| `apps.seo` | Meta tags, JSON-LD builders, sitemap endpoints, bot meta-tag endpoint | `models/metatag_model.py`, `views/schema_builders_view.py`, `views/sitemap_view.py` |
| `apps.core` | Footer badges, exchange rates, exchange-rate tasks | `models/exchange_rate_model.py`, `tasks.py` |
| `program` | Project settings, root URLs, Celery application, WSGI/ASGI, media serving, shared response serializers | `settings.py`, `urls.py`, `celery.py`, `core/media_serve.py` |

Notes:

- `apps.api` is not listed in `INSTALLED_APPS`; it only provides root URL patterns.
- `apps.payments` contains no Django models. Gateway records live in `apps.orders`.
- The custom user model is `accounts.User` and is identified by `phone`, not username.

## 4. Domain model

### Commerce and account relationships

```mermaid
erDiagram
    User ||--o{ Address : owns
    Province ||--o{ City : contains
    City ||--o{ Address : used_by
    Address }o--|| Province : in
    Address }o--|| City : in

    User ||--o| Cart : owns
    Cart ||--o{ CartItem : contains
    ProductVariant ||--o{ CartItem : selected_as

    User ||--o{ WishlistItem : saves
    Product ||--o{ WishlistItem : saved_as

    User ||--o{ Order : places
    Address ||--o{ Order : ships_to
    Cart ||--o{ Order : converted_into
    Order ||--o{ OrderItem : contains
    ProductVariant ||--o{ OrderItem : purchased_as
    Order ||--o{ PaymentTransaction : attempts
    Gateway ||--o{ PaymentTransaction : processes

    Category ||--o{ Product : classifies
    Collection }o--o{ Product : groups
    Category ||--o{ Category : parent_of
    Collection ||--o{ Collection : parent_of

    Product ||--o{ ProductVariant : offers
    ProductSize ||--o{ ProductVariant : sizes
    ProductSize ||--o{ SizeAttribute : has
    Product ||--o{ ProductImage : has
    Product ||--o{ Review : receives
    User ||--o{ Review : writes
    Product ||--o| Audio : has

    Product ||--o{ CustomerGallery : shown_in
    ExchangeRate }o--o{ ProductVariant : prices_with
```

### Content and SEO relationships

```mermaid
erDiagram
    User ||--o{ Post : authors
    Category ||--o{ Post : classifies
    Collection }o--o{ Post : groups
    Post ||--o{ PostMedia : has
    Post ||--o{ Review : receives

    Product ||--o| MetaTag : has
    Category ||--o| MetaTag : has
    Collection ||--o| MetaTag : has
    Post ||--o| MetaTag : has
```

### Important model constraints and semantics

- **User:** extends `AbstractUser` with `username = None`, `USERNAME_FIELD = 'phone'`, unique `phone`, optional unique-less `email`, full name, and avatar. `create_superuser` sets staff/superuser/active flags.
- **OTPCode:** stores phone, a five-digit code, and creation time. Expiry is derived as two minutes after creation in both `OTPCode.is_expired` and `OTPService`.
- **Address:** belongs to a user, references protected `Province`/`City`, and validates that the city belongs to the selected province. A partial unique constraint allows at most one default address per user. View code unsets other defaults when a new default is created or updated.
- **Province / City:** seeded by `import_locations`; the admin is read-only for these models.
- **Category / Collection:** self-referential hierarchies with `PROTECT` on the parent, slug uniqueness, active flags, optional light/dark images, and a check constraint preventing self-parenting. Text fields live in per-language translation rows with a unique `(category, language)` / `(collection, language)` constraint.
- **Product:** slug-unique, has status `draft`/`active`/`archived`, optional category, many collections, featured flag, and `published_at`. Text fields live in `ProductTranslation` rows unique per `(product, language)`.
- **ProductVariant:** slug-free, SKU-unique, belongs to a product and a protected size. Stock is split into `stock` and `reserved_stock`; `available_stock = stock - reserved_stock`. Unique per `(product, size)`. Prices are stored in USD (`base_price_usd`, optional `compare_price_usd`), with a database check that compare price is not below base price when present.
- **ProductImage:** variants of media kind `gallery`, `size_chart`, `fabric_guide`, or `design`. One primary image per product is enforced conditionally.
- **Review:** targets exactly one of a product or a blog post, enforced by a check constraint. One review per `(user, product)` and per `(user, post)`, rating 1–5, moderation status `pending`/`approved`/`rejected`.
- **Audio:** one-to-one with a product; audio file extension is restricted to `mp3`, `wav`, `ogg`, or `m4a`.
- **Cart:** one-to-one with a user when authenticated, UUID `token` for guest carts, and optional `converted_at` metadata. A cart is not single-use.
- **CartItem:** unique per `(cart, variant)`, quantity at least 1.
- **WishlistItem:** unique per `(user, product)`.
- **Order:** protected user and address, optional `SET_NULL` cart, unique order number, UUID public `token`, status and shipping status, monetary totals, timestamps, and expiry. A database check enforces `total_amount = subtotal_amount + shipping_amount - discount_amount`.
- **OrderItem:** protected variant reference plus snapshot fields (`title`, `sku`, `options`, `unit_price`) so later catalog changes do not alter historical orders. Check constraints enforce quantity ≥ 1 and `total_price = unit_price * quantity`.
- **Gateway:** provider origin (`aqayepardakht`, `zarinpal`, `zibal`, `digipay`, `torobpay`), JSON credentials, optional amount bounds, priority, and active flag.
- **PaymentTransaction:** one payment attempt for an order and gateway. Tracks authority, reference ID, amount, status, raw provider response, expiry, and verification time. Constraints enforce unique `(gateway, authority)` when authority is non-empty, and at most one `pending` transaction per order.
- **Post:** slug-unique, single `language` (`fa`/`en`/`ru`/`ar`), author optional, category/collections, Markdown source plus generated sanitized `content_html`, status, featured image, publication timestamps, and view count. The default manager exposes all posts; `Post.published` filters published posts whose `published_at` is in the past. Public queries additionally filter by the requested `lang`.
- **PostMedia:** images or videos attached to a post; video detection is based on file extension.
- **MetaTag:** one-to-one optional relations to product, category, collection, or post. A check constraint requires exactly one target to be set.
- **ExchangeRate:** currency, integer rate, source, and fetch timestamp. Latest rate is determined by `fetched_at`.
- **FooterBadge:** HTML fragments with priority and active flag.

## 5. Request and API execution flow

### Root routing

`program/urls.py` mounts:

- `/admin/`
- `''` → `apps.api.urls`
- `/media/<path>` only when `PARSPACK_BUCKET_NAME` is not set

`apps.api.urls` mounts:

- `/api/schema/`, `/api/swagger/`, `/api/redoc/`
- `/api/auth/` → accounts
- `/api/` → catalog, orders
- `/api/gallery/` → gallery
- `/api/blog/` → blog
- `/api/seo/` → SEO
- `/core/` → footer badges

### API surface

| Area | Endpoints |
| --- | --- |
| Auth | `GET /api/auth/csrf/`, `POST /api/auth/login/`, `POST /api/auth/verify/`, `POST /api/auth/resend/`, `POST /api/auth/logout/`, `GET/PATCH /api/auth/me/` |
| Addresses | `GET/POST /api/auth/addresses/`, `GET/PUT/PATCH/DELETE /api/auth/addresses/{id}/` |
| Locations | `GET /api/auth/provinces/`, `GET /api/auth/provinces/{province_id}/cities/`, `GET /api/auth/cities/` |
| Products | `GET /api/products/`, `GET /api/products/{slug}/`, `GET /api/products/{slug}/reviews/` |
| Categories | `GET /api/categories/`, `GET /api/categories/{slug}/` |
| Collections | `GET /api/collections/`, `GET /api/collections/{slug}/` |
| Reviews | `GET/POST /api/reviews/` (filters: `?product=<slug>`, `?post=<slug>`, `?user=<id>`), `GET/PUT/PATCH/DELETE /api/reviews/{id}/` |
| Audio | `GET /api/audios/`, `GET /api/audios/random/`, `GET /api/audios/{pk}/next/`, `GET /api/audios/{pk}/previous/` |
| Cart | `GET /api/cart/`, `POST /api/cart/items/`, `PATCH/DELETE /api/cart/items/{sku}/` |
| Wishlist | `GET /api/wishlist/`, `POST /api/wishlist/items/`, `DELETE /api/wishlist/items/{slug}/` |
| Orders | `GET/POST /api/orders/`, `GET /api/orders/{token}/`, `POST /api/orders/{token}/cancel/`, `PATCH /api/orders/{token}/address/`, `POST /api/orders/{token}/items/`, `PATCH/DELETE /api/orders/{token}/items/{item_id}/` |
| Checkout / payments | `GET /api/checkout/gateways/`, `POST /api/orders/{token}/pay/`, `GET/POST /api/payments/callback/{gateway_origin}/` |
| Gallery | `GET /api/gallery/customers/`, `GET /api/gallery/customers/{id}/` |
| Blog | `GET /api/blog/posts/`, `GET /api/blog/posts/{slug}/` |
| SEO | `GET /api/seo/site-schema/`, `GET /api/seo/sitemap/posts/`, `GET /api/seo/sitemap/products/`, `GET /api/seo/sitemap/collections/`, `GET /api/seo/sitemap/categories/` |
| Bot | `POST /api/bot/products/` (accepts `title`/`short_description`/`description` for the default language plus optional `translations` keyed by language), `GET/POST /api/bot/sizes/`, `POST /api/blog/bot/posts/create/`, `GET/PUT/PATCH /api/blog/bot/posts/{slug}/`, `POST /api/blog/bot/posts/{slug}/media/`, `DELETE /api/blog/bot/posts/{slug}/media/{pk}/`, `POST /api/seo/bot/metatags/` |
| Torob | `POST /api/torob_api/v3/products` |
| Site | `GET /core/footer-badges/` |

All localized read endpoints accept `?lang=fa|en|ru|ar` (default `fa`, unsupported values return `400`). Localized fields are returned only in the requested language; no cross-language fallback is applied, and product/category/collection listings exclude items without a translation title in that language. Product/category/collection responses keep the same flat `title`/`short_description`/`description` fields resolved for the requested language; blog responses include `language`. The `ContentLanguageAutoSchema` injects and documents this parameter for every view using `ContentLanguageMixin`. Bot product creation accepts optional `translations` keyed by language code alongside default-language flat fields.

### DRF configuration and permissions

Global DRF defaults:

- Authentication: `rest_framework.authentication.SessionAuthentication`.
- Permission: `IsAuthenticated`.
- Schema: `apps.core.schema.ContentLanguageAutoSchema` (extends `drf_spectacular.openapi.AutoSchema`).
- Pagination: `PageNumberPagination`, page size 10, overridden to 20 on most list endpoints with `page_size` up to 100.
- Throttle rates: `otp_request=3/min`, `otp_resend=1/min`, `otp_request_ip=10/min`; throttle classes are applied per view.

Most public catalog, blog, gallery, SEO, cart, and callback views explicitly set `AllowAny`. Orders, wishlist, addresses, profile, and gateway listing use `IsAuthenticated`. Reviews use `IsAuthenticatedOrReadOnly`. Bot endpoints use `HasBotToken`. Torob uses no authentication class and validates its own token.

### Error handling and validation

- DRF serializers raise `ValidationError` for invalid input (400).
- Permission failures produce 401/403 depending on authentication state.
- Object lookups use `get_object_or_404`, scoping ownership where required.
- Checkout service exceptions (`CheckoutError`, `EmptyCartError`, `OutOfStockError`) are translated to 400 responses with a `detail` message.
- OTP throttling raises a custom 429 exception with a retry delay.
- Bot token comparison uses `secrets.compare_digest`.
- Torob feed errors return 403 for a missing/invalid token and 400 for malformed request bodies.
- Payment callback endpoints never return JSON; they redirect to the frontend result page with `status=success`, `failed`, or `error`.
- The OpenAPI schema exposes its own upload/schema routes and is validated cleanly with `manage.py spectacular --validate --fail-on-warn` (`taskfile.yml` `schema-check`).

## 6. Authentication and authorization

### OTP login flow

```mermaid
sequenceDiagram
    participant FE as Frontend
    participant API as Django API
    participant OTP as OTPService
    participant SMS as SMS.ir
    participant Sess as Django session
    participant Cart as CartService

    FE->>API: GET /api/auth/csrf/
    API-->>FE: csrftoken cookie
    FE->>API: POST /api/auth/login/ {phone}
    API->>OTP: create 5-digit code
    API->>SMS: send verification template
    API-->>FE: detail (+ code only in DEBUG)
    FE->>API: POST /api/auth/verify/ {phone, code, full_name?}
    API->>OTP: verify and delete code
    API->>API: get_or_create User by phone
    API->>Sess: login(user)
    API->>Cart: merge guest cart from cart_token cookie
    API-->>FE: user data and delete cart_token cookie
```

Details:

- OTP codes are five digits, valid for two minutes, and consumed on successful verification. Expired codes are deleted on verification.
- Login and resend both create a new OTP. The code is returned in the response only when `DEBUG` is true.
- `verify` creates a user if the phone is unknown. A provided full name fills an empty existing name but does not overwrite an existing name.
- Successful verification logs the user into a Django session.
- If a `cart_token` cookie exists, the guest cart is merged into the user's cart and the cookie is deleted.

### Session, CSRF, and CORS

- `SESSION_COOKIE_SAMESITE` and `CSRF_COOKIE_SAMESITE` are `Lax`.
- `CSRF_COOKIE_HTTPONLY` is false so frontend JavaScript can read the CSRF cookie and send `X-CSRFToken`.
- Secure session/CSRF cookies and trusted proxy headers are enabled when `DEBUG` is false.
- `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` both come from `DJANGO_FRONTEND_ORIGINS`; credentials are allowed.
- Optional `DJANGO_COOKIE_DOMAIN` allows sharing cookies across subdomains.

### Authorization rules

- Address access is filtered to `request.user`.
- Orders are always looked up by `token` **and** `user=request.user`; the UUID is a public identifier but not an authorization boundary by itself.
- Carts are resolved from the session user or the guest `cart_token` cookie.
- Reviews are publicly readable with approved-only filtering, except that authenticated users also see their own pending/rejected reviews and staff see all. Only the author or staff can modify or delete a review. The same visibility rules apply when filtering reviews by user or post.
- Product detail exposes `is_in_wishlist` for the authenticated user.
- Admin access requires `is_staff`/`is_superuser`.

### Bot and Torob authorization

- Bot endpoints require `X-Bot-Token` to match `settings.BOT_API_TOKEN` with a constant-time comparison. If either value is empty, access is denied.
- Torob feed requests require `X-Torob-Token`. Outside `DEBUG`, the token is decoded as an EdDSA JWT against a bundled Ed25519 public key, with `exp`, `nbf`, and `aud` required. The audience is checked against the request host. In `DEBUG`, the header is still required but signature verification is skipped.

## 7. Catalog and pricing architecture

### Product listing

`ProductViewSet` lists only `status='active'` products. Its queryset:

- Selects the category and prefetches active variants and gallery images.
- Annotates average rating and review count from approved reviews.
- Computes `min_price` as a correlated subquery over active variants, ordered by `base_price_usd`.
- Computes `has_variants` and `has_stock` with correlated `Exists` subqueries.
- Uses `distinct()`.

The custom `AliasingOrderingFilter` supports a public `price` alias for the internal `min_price` annotation, always applies `-has_stock` first so out-of-stock products sort last, and appends an `-id` tie-breaker for stable pagination. Supported ordering fields are `created_at`, `published_at`, `title`, and `min_price` (public alias `price`).

Filters: collection slugs, category slug, featured, and `in_stock`. Search covers title, slug, and short description.

### Pricing pipeline

1. Variants store `base_price_usd` and optional `compare_price_usd`.
2. `ProductVariant.price` and `.compare_price` read the latest `ExchangeRate` where `currency='USD'`, ordered by `-fetched_at`.
3. The rate is cached for 300 seconds under `catalog:latest_usd_exchange_rate`.
4. Local price = `round_half_up(base_price_usd * rate / 10,000) * 10,000`, returned as an integer.
5. If no exchange rate exists, `price` and `compare_price` return `None` and an error is logged. Serializers then output `null`.

Consequences:

- No prices are usable until at least one USD exchange rate exists. Checkout multiplies `variant.price` by quantity and would fail if the value is `None`.
- Compare price is only meaningful when it is greater than the base price.
- Admin product lists aggregate the raw USD minimum/maximum and convert them through the same helper.

### Reviews

- Creating or updating a review sets its status back to `pending`.
- A review targets exactly one of a product or a blog post. A user may have only one review per product and one review per post.
- Product reviews keep the existing product behavior; post reviews are accepted only for published posts with `allow_comments=True`.
- `GET /api/reviews/` accepts `product`, `post`, and `user` query filters. The product `reviews` action filters approved reviews for anonymous users, approved plus own reviews for authenticated users, and all reviews for staff; the main reviews endpoint applies the same visibility rules.
- Admin actions approve or reject reviews in bulk.

### Media kinds and audio

- Gallery images are the only images used for product cards and Torob feeds.
- Size-chart, fabric-guide, and design images are stored but not treated as gallery media.
- Audio is optional and one-to-one with a product; public audio endpoints expose ordering, next, previous, and random navigation.

### Torob feed

`POST /api/torob_api/v3/products` returns active variants of active products. Supported request modes:

- `{"page_urls": [...]}`: resolve product URLs of the form `/products/{slug}/?variant={sku}`.
- `{"page_uniques": [...]}`: resolve by SKU.
- `{"page": n, "sort": ...}`: paginated results; sorts `date_added_desc`, `desc_added_date`, `desc_updated_date`, `date_updated_desc`.
- `{"sort": "product_id_desc" | "desc_id_product", "cursor": "..."}`: cursor pagination by descending variant ID.

Page size is 100. Each item includes page unique (SKU), page URL, product group ID, title, current/old prices, availability, category, gallery image links, short description, size attributes as specs, and timestamps. Titles are suffixed with ` یونیسکس` (unisex) within the 500-character limit. Out-of-stock variants are emitted with `current_price=0` and `old_price=null`. The site base URL comes from `settings.SITE_URL` (or an optional `BASE_SITE_URL` that is not defined in settings); media URLs are built from the incoming request scheme and host.

## 8. Cart and wishlist architecture

### Cart lifecycle

- An authenticated user has one persistent `Cart` (`OneToOneField`). It is emptied after checkout but reused for future orders.
- A guest cart is resolved from the `cart_token` cookie. If the cookie is absent, `GET /api/cart/` creates a cart and sets the cookie (`httponly`, `SameSite=Lax`, secure outside `DEBUG`, 30-day lifetime).
- Adding an item accepts a SKU and quantity, requires an active variant, merges quantity if the variant is already in the cart, and checks against `available_stock`, not raw stock.
- Limits: maximum 20 units per line and 100 distinct lines per cart.
- Updating quantity re-checks available stock. Removing an item deletes the line.
- On login, a guest cart referenced by `cart_token` is merged into the user's cart. For duplicate variants, quantities are summed and capped at available stock; otherwise items are moved. The guest cart is deleted.

Cart totals in serializers are derived from current variant prices; carts do not store monetary totals.

### Wishlist

- Authenticated only.
- Maximum 50 items per user; adding an existing product is a no-op.
- Stored per `(user, product)` and returned newest first.

## 9. Order and checkout lifecycle

### Creation and reservation

```mermaid
sequenceDiagram
    participant FE as Frontend
    participant API as Orders API
    participant CS as CheckoutService
    participant DB as Database
    participant Cart as Cart

    FE->>API: POST /api/orders/ {address_id, customer_note}
    API->>API: validate address belongs to user
    API->>Cart: load user's cart
    API->>CS: create_order_from_cart(cart, address)
    CS->>DB: lock variants (SELECT FOR UPDATE, sorted by id)
    CS->>DB: create Order (pending_payment, expires in 15 min)
    CS->>DB: create OrderItems with snapshots
    CS->>DB: increment variant.reserved_stock
    CS->>DB: delete cart items, set cart.converted_at
    CS-->>API: Order
    API-->>FE: 201 OrderSerializer
```

`create_order_from_cart` is the single canonical order-creation path. It:

- Rejects an empty cart.
- Locks relevant variants in sorted ID order to avoid deadlocks.
- Creates the order with status `pending_payment` and `expires_at = now + 15 minutes`.
- Validates every variant is active and has enough `available_stock`.
- Snapshots title, SKU, options, unit price, and line total on each `OrderItem`.
- Increases `reserved_stock` for each variant without deducting real stock yet.
- Recomputes subtotal and total, clears the cart, and records `converted_at`.
- Rolls back everything if any item is out of stock or invalid.

Order numbers are generated after insert as `100000 + pk`. Public order tokens are UUIDs.

### Order state model

```mermaid
stateDiagram-v2
    [*] --> pending_payment: create from cart
    pending_payment --> paid: gateway verify or admin manual paid
    pending_payment --> cancelled: user cancel / admin cancel / order delete signal
    pending_payment --> expired: expiry task or admin force-expire
    paid --> refunded: admin mark refunded
    refunded --> [*]
    cancelled --> [*]
    expired --> [*]
```

Shipping status is tracked independently as `pending`, `processing`, `shipped`, `delivered`, or `returned`.

### Stock bookkeeping

- **Reserve:** pending orders hold units in `reserved_stock`.
- **Finalize paid:** on successful payment, real `stock` and `reserved_stock` are both reduced by the ordered quantities.
- **Release:** cancellation and expiry reduce `reserved_stock` only.
- **Refund:** `mark_order_refunded` changes status only; it does not restock and does not call the gateway.
- **Manual paid:** admin offline confirmation finalizes stock and sets `paid_at` without creating a `PaymentTransaction`.
- **Admin item edits:** for pending orders the change adjusts `reserved_stock`; for paid orders it adjusts `stock`. The admin formset validates the entire requested item set against the appropriate allocation cap before writing.
- **Order deletion:** a `pre_delete` signal cancels a pending order and releases its reserved stock.

### Editing pending orders

Only orders that are `pending_payment` and not expired are editable. The API supports:

- Changing the address.
- Adding a line item by variant SKU.
- Changing item quantity.
- Removing an item, unless it is the last item.

Every successful edit recalculates totals and marks any pending `PaymentTransaction` as failed. This frees the one-pending-transaction-per-order constraint and forces the next payment attempt to use current order data.

### Expiry and cleanup

- `expire_pending_orders` runs every 10 seconds, transitions expired pending orders to `expired`, and releases reserved stock.
- Status transitions use conditional `UPDATE ... WHERE status=...` claims, so payment callbacks and expiry can race safely.
- Cancellation and expiry are idempotent because they only act on orders still in `pending_payment`.

## 10. Payment architecture

### Adapter contract

`apps.payments.adapters.base.BaseGatewayAdapter` is the interface used by checkout code. Each adapter wraps one `Gateway` row and implements:

- `request_payment(...) -> PaymentRequestResult(authority, redirect_url, raw_response)`
- `verify_payment(...) -> PaymentVerifyResult(success, ref_id, raw_response, error_code, error_message)`
- `extract_callback_params(request) -> (authority, 'OK' | 'NOK')`

`registery.py` maps `Gateway.Origin` values to adapter classes. Adding a gateway requires a new adapter, a new origin value, and one registry entry.

### Payment request and callback flow

```mermaid
sequenceDiagram
    participant FE as Frontend
    participant API as Django API
    participant PS as PaymentService
    participant DB as Database
    participant GW as Gateway
    participant CB as Callback view

    FE->>API: POST /api/orders/{token}/pay/ {gateway_id}
    API->>PS: create_payment_transaction(order, gateway, request)
    PS->>DB: lock order, cancel existing pending transactions
    PS->>DB: create PaymentTransaction (pending, amount in Toman)
    PS->>GW: adapter.request_payment(amount * 10 Rial)
    GW-->>PS: authority + redirect URL
    PS->>DB: save authority and raw response
    API-->>FE: {redirect_url}
    FE->>GW: full-page redirect
    GW->>CB: GET/POST /api/payments/callback/{origin}/
    CB->>PS: handle_payment_callback(authority, status)
    PS->>GW: adapter.verify_payment(...)
    GW-->>PS: verified result
    PS->>DB: mark transaction success, finalize stock, mark order paid
    CB-->>FE: redirect to FRONTEND_BASE_URL/orders/{token}/result?status=...
```

### Provider behavior

| Origin | Credentials keys (in `Gateway.credentials`) | Request amount | Callback parameters | Notes |
| --- | --- | --- | --- | --- |
| `zarinpal` | `merchant_id`, `access_token`, optional `sandbox` | Rial | `Authority`, `Status` | Uses the `zarinpal-py-sdk`. |
| `zibal` | `merchant`, optional `sandbox` | Rial | `trackId`, `success` | Verifies result 100 or already-verified 201 and checks amount. |
| `aqayepardakht` | `pin`, optional `sandbox` | Rial converted to Toman internally (`amount / 10`) | `transid`, `status` | Verifies code 1 or already-verified 2. |
| `digipay` | `client_id`, `client_secret`, `username`, `password` | Rial | `trackingCode`, `status` (assumed) | Digipay client performs OAuth token caching and ticket create/verify/deliver/reverse calls. |
| `torobpay` | `client_id`, `client_secret`, `username`, `password` | Rial | `transactionId`, `state` | Requires address, postal code, customer name, city, province, and phone; also supports eligibility, status inquiry, settle, revert, and cancel. |

Additional details:

- `PaymentTransaction.amount` is stored in Toman. `payment_service` multiplies by 10 before calling adapters, because most providers expect Rial; the Aqaye Pardakht adapter divides by 10 again because that provider expects Toman.
- `create_payment_transaction` rejects orders that are no longer payable, cancels any existing pending transaction for the order, then creates a new transaction with a 20-minute expiry.
- The callback view is public and resolves the adapter class from the URL origin before looking up a transaction.
- `handle_payment_callback` locks the transaction, returns immediately if it is not pending (idempotency), fails it when the gateway reports non-OK, otherwise verifies with the provider. A successful verification sets the transaction to `success`, stores the reference ID, finalizes stock, and marks the order paid.
- TorobPay stores its `paymentToken` inside `raw_response`; verification and revert read it from there. Failed or rejected TorobPay verification triggers a revert attempt. Settlement is implemented in `settle_payment_transaction` but is not called by the checkout or callback flow.
- Gateway `min_amount`/`max_amount` fields are not enforced by the generic payment service. `is_gateway_available_for_order` exists but is not wired into the payment view. TorobPay enforces its own Rial bounds inside its adapter.
- `CHECKOUT_CALLBACK_BASE_URL` is loaded from the environment but not used; the callback URL is built with `request.build_absolute_uri`.

### Payment statuses

`pending`, `success`, `failed`, and `canceled`. A pending transaction is unique per order. Transactions are read-only in the admin, which provides an audit view of gateway attempts and raw responses.

## 11. Background tasks and asynchronous processing

Celery configuration:

- Broker: `${REDIS_URL}/0`; result backend: `${REDIS_URL}/1`.
- JSON serialization only.
- Task tracking enabled; hard time limit 5 minutes, soft limit 4 minutes.
- Prefetch multiplier 1 and late acknowledgment, so a task is acknowledged only after completion.
- Broker connection retry on startup.

| Task | Schedule | Behavior |
| --- | --- | --- |
| `apps.orders.tasks.expire_pending_orders` | Every 10 seconds | Finds pending orders past `expires_at`, calls `expire_order` per order, releases reserved stock. |
| `apps.orders.tasks.cleanup_stale_guest_carts` | Daily 03:00 | Deletes guest carts untouched for 30 days, in batches of 500. Does not touch authenticated users' carts. |
| `apps.orders.tasks.purge_old_orders` | Daily 03:30 | Deletes orders in `expired` or `cancelled` state whose `updated_at` is older than 90 days. Never removes paid or refunded orders. |
| `apps.core.tasks.delete_old_exchange_rates` | Daily 04:00 | Deletes exchange-rate rows older than 30 days per currency while always keeping the latest row for each currency. |
| `apps.core.tasks.update_usd_exchange_rate` | Every 10 minutes | Fetches `https://netarz.ir/api/fx/v1/rates/USD` with `NETARZ_TOKEN`, stores `data.mid` if it differs from the latest rate. Retries network errors with backoff. |

The guest-cart and order-retention windows can be overridden through `GUEST_CART_STALE_DAYS` and `ORDER_RETENTION_DAYS` settings, but neither is populated from environment variables in `settings.py`.

## 12. External service integrations

| Service | Purpose | Configuration |
| --- | --- | --- |
| SMS.ir | Send OTP verification codes | `SMS_IR_API_KEY`, `SMS_TEMPLATE_ID`; uses `send_verify_code` with an `OTP` parameter. |
| Netarz | USD/IRT exchange rate | `NETARZ_TOKEN`; fetched by Celery every 10 minutes. |
| Torob | Inbound product-feed client | `SITE_URL`, `X-Torob-Token` EdDSA JWT verification, bundled public key. |
| Zarinpal | Payment gateway | `Gateway.credentials` via admin; optional `sandbox`. |
| Zibal | Payment gateway | `Gateway.credentials` via admin; optional `sandbox`. |
| Aqaye Pardakht | Payment gateway | `Gateway.credentials` via admin; optional `sandbox` or `pin='sandbox'`. |
| Digipay | Installment/BNPL payment gateway | `Gateway.credentials` via admin; OAuth token and ticket APIs. |
| TorobPay | Payment gateway | `Gateway.credentials` via admin; token auth and payment APIs. |
| S3-compatible storage (Parspack) | Media storage | `PARSPACK_*` variables; enabled by `PARSPACK_BUCKET_NAME`. |

### Digipay client

`apps/payments/digipay` contains a small client:

- `DigipayAuthClient` obtains and caches OAuth access/refresh tokens per gateway.
- `BaseDigipayService` adds standard headers, JSON handling, timeout, and a single retry after a 401.
- `DigipayTicketService` creates purchase tickets and exposes verify, deliver, and reverse calls.

The adapter and ticket module contain explicit TODO comments: callback parameter names and the exact verify/deliver/reverse URL shapes are not fully confirmed. The current payment service does not persist the `provider_id` required by Digipay verification, so the Digipay flow is present but not fully production-verified.

## 13. Media, static files, and SEO

### Media

- With `PARSPACK_BUCKET_NAME` unset, Django uses `FileSystemStorage` and `program/urls.py` registers `/media/<path>` through `serve_media`.
- `serve_media` safely joins paths under `MEDIA_ROOT`, rejects traversal, supports `Last-Modified`, `ETag`, and 304 responses, and sets `Cache-Control: public, max-age=0, must-revalidate`.
- With `PARSPACK_BUCKET_NAME` set, S3-compatible storage is used with public-read objects, no overwrite, path-style addressing, and S3v4 signatures. The local media route is not registered in that mode.
- `sync_media` provides a two-way sync between local `MEDIA_ROOT` and the configured default storage, with dry-run and one-direction modes.

### Static files

- `STATIC_URL=/static/`, `STATIC_ROOT=staticfiles`, and source files in `static`.
- WhiteNoise uses `CompressedManifestStaticFilesStorage`.

### SEO

- `MetaTag` records are attached through one-to-one relations to products, categories, collections, or posts, and are edited inline in the admin.
- `schema_builders_view.py` builds JSON-LD for products, collection/category pages, blog articles, breadcrumbs, organizations, and websites. Product schemas emit a single offer for one active variant and an aggregate offer for multiple variants; aggregate ratings are emitted only when at least three approved reviews exist.
- `SiteSchemaView` returns organization and website schemas and is cached for six hours.
- Sitemap endpoints return `{slug, updated_at}` lists for published posts and active products, collections, and categories. They intentionally have no pagination.
- Schema builders read `SITE_URL`, `SITE_NAME`, `SEO_PRICE_CURRENCY`, and `SEO_SOCIAL_LINKS` at import time; `SITE_URL` must be configured for valid schema output.

## 14. Architectural decisions and constraints

### Deliberate decisions visible in the code

- **Headless API with session authentication:** the frontend and API may live on different origins but share a parent domain so `SameSite=Lax` cookies work. CSRF cookies are readable by JavaScript, and CORS allows credentials.
- **Public UUID order tokens:** orders are addressed by unguessable UUIDs rather than internal IDs or a "current order" cookie. Every authenticated order lookup still filters by user.
- **Order line snapshots:** titles, SKUs, options, and unit prices are copied into `OrderItem` so catalog edits do not rewrite history.
- **USD source prices:** storing prices in USD keeps discount ratios stable across exchange-rate movements; displayed local prices are computed from the latest rate and rounded to 10,000 IRT.
- **Reserve-then-deduct inventory:** pending orders reserve stock; only verified payment deducts real stock. Expiry and cancellation release reservations.
- **Adapter registry:** payment providers are isolated behind one interface, and checkout/payment services never import concrete adapters directly.
- **Explicit admin status actions:** order status changes are actions rather than free-form edits, keeping item-edit stock bookkeeping consistent.
- **Idempotent callbacks:** the callback handler locks the transaction, returns early for non-pending transactions, and can be safely invoked repeatedly.
- **Batched cleanup:** cleanup tasks delete in batches to avoid long table locks.
- **Late-ack Celery tasks:** tasks are acknowledged after completion so a crashed worker does not silently lose work.

### Verified limitations and gaps

- There is no automated test suite in the repository.
- `compose.yml` references `dockerfile: Dockerfile`, but the repository file is lowercase `dockerfile`; the build fails on case-sensitive filesystems.
- `BOT_API_TOKEN` and `PARSPACK_*` are supported by settings but not documented in `.env.example`.
- `CHECKOUT_EXPIRE_MINUTES` in `.env.example` is not read; the value is hard-coded to 15 in `program/settings.py`.
- `CHECKOUT_CALLBACK_BASE_URL`, `TOROB_MEDIA_BASE_URL`, and `SMS_IR_LINE_NUMBER` are loaded but not used by the current implementation.
- `ORDER_PAYMENT_TIMEOUT_MINUTES` is defined in settings but unused.
- The product listing requires an `ExchangeRate` row before variant prices can be computed; checkout cannot price an order without one.
- Digipay callback and verification details remain marked as TODO in the source, and `provider_id` is not persisted for verification.
- TorobPay settlement is implemented but not invoked automatically.
- `is_gateway_available_for_order` and Gateway amount bounds are not wired into payment creation.
- Payment transaction `expires_at` is stored but not enforced by a cleanup task or the callback handler.
- The blog `author` filter targets `author__username`, but the custom user model has no `username` field; that filter is effectively unusable.
- `task flower` requires the Flower package, which is not declared in `pyproject.toml`.
- Cache-backed throttling and the exchange-rate cache use the process-local Django cache; they are not shared between web workers.
