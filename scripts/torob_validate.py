import math
import re
import statistics
from collections import Counter, defaultdict
from datetime import datetime

import requests
from django.conf import settings
from django.test import override_settings
from rest_framework.test import APIClient

from apps.catalog.torob.feed import base_queryset

API_HOST = 'api.adagiostyle.ir'
ENDPOINT = '/api/torob_api/v3/products'
CHECK_IMAGES_HTTP = True
CHECK_IMAGE_SIZE = True
CHECK_PAGE_URLS_HTTP = True
HTTP_TIMEOUT = 20
MAX_SAMPLES = 8

REQUIRED_KEYS = {
    'page_unique',
    'page_url',
    'title',
    'current_price',
    'availability',
    'image_links',
    'spec',
    'date_added',
}
OPTIONAL_KEYS = {
    'product_group_id',
    'subtitle',
    'old_price',
    'category_name',
    'short_desc',
    'guarantee',
    'date_updated',
    'seller_name',
    'seller_city',
}
MAX_LEN = {
    'page_unique': 200,
    'page_url': 1500,
    'product_group_id': 200,
    'title': 500,
    'subtitle': 500,
    'category_name': 200,
    'short_desc': 500,
    'guarantee': 200,
}

client = APIClient(raise_request_exception=False)
checks = []
violations = defaultdict(list)
violation_levels = {}


def record(level, name, message=''):
    checks.append((level, name, message))
    print(f'[{level}] {name}' + (f' :: {message}' if message else ''))


def flag(rule, subject, message, level='FAIL'):
    violation_levels[rule] = level
    violations[rule].append(f'{subject}: {message}')


def flush_rule(rule, label=None):
    label = label or rule
    items = violations.get(rule)
    if not items:
        record('PASS', label)
        return
    samples = '; '.join(items[:MAX_SAMPLES])
    more = f' (+{len(items) - MAX_SAMPLES} more)' if len(items) > MAX_SAMPLES else ''
    record(violation_levels.get(rule, 'FAIL'), label, f'{len(items)} violations -> {samples}{more}')


def call(body=None, raw=None, token='x', host=API_HOST):
    headers = {'HTTP_HOST': host, 'HTTP_X_FORWARDED_PROTO': 'https'}
    if token is not None:
        headers['HTTP_X_TOROB_TOKEN'] = token
    if raw is not None:
        return client.generic('POST', ENDPOINT, data=raw, content_type='application/json', secure=True, **headers)
    return client.post(ENDPOINT, data=body, format='json', secure=True, **headers)


def body_of(response):
    try:
        return response.json()
    except Exception:
        return None


def is_int(value):
    return type(value) is int


def parse_aware(value):
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo is not None else None


def http_probe(url, method='HEAD'):
    try:
        response = requests.request(method, url, timeout=HTTP_TIMEOUT, allow_redirects=True, stream=True)
        status, content_type = response.status_code, response.headers.get('content-type', '')
        response.close()
        if method == 'HEAD' and status in (403, 405, 501):
            return http_probe(url, 'GET')
        return status, content_type
    except requests.RequestException as exc:
        return type(exc).__name__, ''


def validate_item(item):
    subject = item.get('page_unique', '<missing page_unique>') if isinstance(item, dict) else '<not a dict>'
    if not isinstance(item, dict):
        flag('schema.item_is_object', subject, 'item is not an object')
        return

    keys = set(item)
    for key in REQUIRED_KEYS - keys:
        flag('schema.required_keys', subject, f'missing {key}')
    for key in keys - REQUIRED_KEYS - OPTIONAL_KEYS:
        flag('schema.unknown_keys', subject, f'unexpected key {key}', 'WARN')

    for key, limit in MAX_LEN.items():
        value = item.get(key)
        if value is None:
            continue
        if not isinstance(value, str):
            flag('schema.string_types', subject, f'{key} is {type(value).__name__}')
        elif len(value) > limit:
            flag('schema.max_lengths', subject, f'{key} length {len(value)} > {limit}')

    for key in ('page_unique', 'page_url', 'title'):
        if key in item and (not isinstance(item[key], str) or not item[key].strip()):
            flag('schema.nonempty_required_strings', subject, f'{key} empty or not a string')

    url = item.get('page_url')
    if isinstance(url, str):
        if not re.match(r'^https?://[^/\s]+', url):
            flag('schema.page_url_absolute', subject, f'not absolute: {url}')
        elif url.startswith('http://'):
            flag('schema.page_url_https', subject, f'uses http: {url}', 'WARN')

    group = item.get('product_group_id')
    if group is not None and not isinstance(group, str):
        flag('schema.product_group_id_string', subject, f'type {type(group).__name__}')

    price = item.get('current_price')
    if not is_int(price):
        flag('schema.current_price_int', subject, f'type {type(price).__name__} value {price!r}')
    elif price < 0:
        flag('schema.current_price_non_negative', subject, f'negative {price}')

    old_price = item.get('old_price')
    if old_price is not None:
        if not is_int(old_price):
            flag('schema.old_price_int', subject, f'type {type(old_price).__name__}')
        elif is_int(price) and old_price <= price:
            flag('semantic.old_price_greater_than_current', subject, f'old {old_price} <= current {price}', 'WARN')

    availability = item.get('availability')
    if not isinstance(availability, bool):
        flag('schema.availability_bool', subject, f'type {type(availability).__name__}')
    elif is_int(price):
        if availability and price == 0:
            flag('semantic.free_product', subject, 'available with price 0 (shown as free)')
        if not availability and price != 0:
            flag(
                'semantic.unavailable_price_zero',
                subject,
                f'unavailable but current_price={price} (spec says use 0)',
                'WARN',
            )

    images = item.get('image_links')
    if not isinstance(images, list) or not images:
        flag('schema.image_links_non_empty', subject, 'image_links empty or not a list')
    else:
        if len(set(images)) != len(images):
            flag('schema.image_links_duplicates', subject, 'duplicate image links', 'WARN')
        for image_url in images:
            if not isinstance(image_url, str) or not re.match(r'^https?://[^/\s]+', image_url):
                flag('schema.image_links_absolute', subject, f'not absolute: {image_url!r}')
            elif len(image_url) > 1000:
                flag('schema.image_links_length', subject, f'length {len(image_url)} > 1000')

    spec = item.get('spec')
    if not isinstance(spec, dict):
        flag('schema.spec_dict', subject, f'type {type(spec).__name__}')
    else:
        for key, value in spec.items():
            if not isinstance(key, str) or not (isinstance(value, str) or is_int(value)):
                flag('schema.spec_values', subject, f'{key!r}: {value!r}')

    added = parse_aware(item.get('date_added'))
    if added is None:
        flag('schema.date_added_aware_iso', subject, f'invalid {item.get("date_added")!r}')
    updated_raw = item.get('date_updated')
    if updated_raw is not None:
        updated = parse_aware(updated_raw)
        if updated is None:
            flag('schema.date_updated_aware_iso', subject, f'invalid {updated_raw!r}')
        elif added is not None and updated < added:
            flag('semantic.updated_before_added', subject, 'date_updated < date_added', 'WARN')


def validate_envelope(data, label, expect_page=None):
    if not isinstance(data, dict):
        flag('envelope.is_object', label, 'response is not an object')
        return False
    if data.get('api_version') != 'torob_api_v3':
        flag('envelope.api_version', label, f'got {data.get("api_version")!r}')
    for key in ('total', 'max_pages', 'products'):
        if key not in data:
            flag('envelope.required_keys', label, f'missing {key}')
    if not isinstance(data.get('products'), list):
        flag('envelope.products_list', label, 'products is not a list')
        return False
    if expect_page is not None:
        if not is_int(data.get('current_page')) or data.get('current_page') != expect_page:
            flag('envelope.current_page', label, f'expected {expect_page}, got {data.get("current_page")!r}')
    if len(data['products']) > 100:
        flag('envelope.page_size_max_100', label, f'{len(data["products"])} products')
    return True


def crawl_pages(sort):
    products = []
    page = 1
    max_pages = None
    while True:
        response = call({'page': page, 'sort': sort})
        label = f'{sort} page {page}'
        if response.status_code != 200:
            flag('crawl.http_200', label, f'status {response.status_code}')
            break
        data = body_of(response)
        if not validate_envelope(data, label, expect_page=page):
            break
        total, max_pages = data.get('total'), data.get('max_pages')
        if not is_int(total) or not is_int(max_pages):
            flag('envelope.total_max_pages_int', label, f'total={total!r} max_pages={max_pages!r}')
            break
        expected_max = max(1, math.ceil(total / 100))
        if max_pages != expected_max:
            flag('envelope.max_pages_consistent', label, f'max_pages {max_pages} vs ceil(total/100) {expected_max}')
        if page < max_pages and len(data['products']) != 100:
            flag('envelope.full_pages', label, f'non-last page has {len(data["products"])} products')
        products.extend(data['products'])
        if page >= max_pages:
            if total != len(products):
                flag('envelope.total_matches_items', sort, f'total={total} but received {len(products)} items')
            break
        page += 1
    return products


def crawl_cursor():
    products = []
    cursor = None
    for step in range(1, 1000):
        body = {'sort': 'product_id_desc'}
        if cursor is not None:
            body['cursor'] = cursor
        response = call(body)
        label = f'cursor step {step}'
        if response.status_code != 200:
            flag('cursor.http_200', label, f'status {response.status_code}')
            break
        data = body_of(response)
        if not validate_envelope(data, label):
            break
        for key in ('total', 'max_pages', 'next_cursor'):
            if key not in data:
                flag('cursor.keys_present', label, f'missing {key}')
        next_cursor = data.get('next_cursor')
        if next_cursor is not None and not isinstance(next_cursor, str):
            flag('cursor.next_cursor_string', label, f'type {type(next_cursor).__name__}')
        products.extend(data['products'])
        if next_cursor is None:
            break
        if len(data['products']) != 100:
            flag('cursor.full_pages', label, f'non-last page has {len(data["products"])} products')
        cursor = next_cursor
    else:
        flag('cursor.terminates', 'cursor', 'did not terminate in 1000 steps')
    return products


def check_request_validation():
    print('\n=== request validation ===')
    cases = [
        ('empty object', {}, None, 400),
        ('empty body', None, '', 400),
        ('invalid json', None, '{bad', 400),
        ('json list body', None, '[]', 400),
        ('page without sort', {'page': 1}, None, 400),
        ('invalid sort', {'page': 1, 'sort': 'bad'}, None, 400),
        ('page zero', {'page': 0, 'sort': 'date_added_desc'}, None, 400),
        ('page as string', {'page': '1', 'sort': 'date_added_desc'}, None, 400),
        ('cursor mode with page sort', {'sort': 'date_added_desc'}, None, 400),
        ('cursor mode with page', {'sort': 'product_id_desc', 'page': 1}, None, 400),
        ('cursor not numeric', {'sort': 'product_id_desc', 'cursor': 'abc'}, None, 400),
        ('cursor as int', {'sort': 'product_id_desc', 'cursor': 123}, None, 400),
        ('page with limit', {'page': 1, 'sort': 'date_added_desc', 'limit': 10}, None, 400),
        ('empty page_urls', {'page_urls': []}, None, 400),
        ('page_urls not list', {'page_urls': 'x'}, None, 400),
        ('page_uniques non strings', {'page_uniques': [1]}, None, 400),
        ('page_urls plus page', {'page_urls': ['a'], 'page': 1}, None, 400),
        ('page_urls plus page_uniques', {'page_urls': ['a'], 'page_uniques': ['b']}, None, 400),
        ('valid page date_added_desc', {'page': 1, 'sort': 'date_added_desc'}, None, 200),
        ('valid page date_updated_desc', {'page': 1, 'sort': 'date_updated_desc'}, None, 200),
        ('valid cursor first request', {'sort': 'product_id_desc'}, None, 200),
    ]
    for name, body, raw, expected in cases:
        response = call(body=body, raw=raw)
        if response.status_code == expected:
            record('PASS', f'request: {name} -> {expected}')
        else:
            record('FAIL', f'request: {name}', f'expected {expected}, got {response.status_code}')

    response = call({'page': 1})
    data = body_of(response) or {}
    if response.status_code == 400 and data.get('error') == 'sort parameter is not provided':
        record('PASS', 'request: error body matches spec example')
    else:
        record('FAIL', 'request: error body', f'status {response.status_code} body {data}')


def check_auth():
    print('\n=== authentication ===')
    record('INFO', 'settings.DEBUG', str(settings.DEBUG))
    if settings.DEBUG:
        record('FAIL', 'DEBUG is True', 'signature verification is skipped in the view')
    response = call({'page': 1, 'sort': 'date_added_desc'}, token=None)
    record('INFO', 'missing token status', str(response.status_code))
    if not settings.DEBUG:
        response = call({'page': 1, 'sort': 'date_added_desc'}, token='x')
        if response.status_code in (401, 403):
            record('PASS', 'garbage token rejected', f'status {response.status_code}')
        else:
            record('FAIL', 'garbage token accepted', f'status {response.status_code}')
        record(
            'INFO', 'spec diagram shows 401 for invalid signature', 'view returns 403; confirm with Torob token guide'
        )


def check_items(items):
    print('\n=== item schema ===')
    for item in items:
        validate_item(item)
    rules = [
        'schema.item_is_object',
        'schema.required_keys',
        'schema.unknown_keys',
        'schema.string_types',
        'schema.max_lengths',
        'schema.nonempty_required_strings',
        'schema.page_url_absolute',
        'schema.page_url_https',
        'schema.product_group_id_string',
        'schema.current_price_int',
        'schema.current_price_non_negative',
        'schema.old_price_int',
        'schema.availability_bool',
        'schema.image_links_non_empty',
        'schema.image_links_duplicates',
        'schema.image_links_absolute',
        'schema.image_links_length',
        'schema.spec_dict',
        'schema.spec_values',
        'schema.date_added_aware_iso',
        'schema.date_updated_aware_iso',
        'semantic.free_product',
        'semantic.unavailable_price_zero',
        'semantic.old_price_greater_than_current',
        'semantic.updated_before_added',
    ]
    for rule in rules:
        flush_rule(rule)

    uniques = [item.get('page_unique') for item in items if isinstance(item, dict)]
    urls = [item.get('page_url') for item in items if isinstance(item, dict)]
    for name, values in (('page_unique', uniques), ('page_url', urls)):
        duplicates = [value for value, count in Counter(values).items() if count > 1]
        if duplicates:
            record('FAIL', f'{name} unique across feed', f'{len(duplicates)} duplicates, e.g. {duplicates[:3]}')
        else:
            record('PASS', f'{name} unique across feed')

    prices = sorted(
        item['current_price'] for item in items if is_int(item.get('current_price')) and item['current_price'] > 0
    )
    if prices:
        record(
            'INFO',
            'price sanity (Toman expected)',
            f'min={prices[0]:,} median={int(statistics.median(prices)):,} max={prices[-1]:,}',
        )
    record('INFO', 'items in feed', str(len(items)))


def check_sort_order(items_added, items_updated):
    print('\n=== sort order ===')
    for label, items, key in (
        ('date_added_desc', items_added, 'date_added'),
        ('date_updated_desc', items_updated, 'date_updated'),
    ):
        stamps = [parse_aware(item.get(key)) for item in items]
        if any(stamp is None for stamp in stamps):
            record('FAIL', f'{label} order', f'unparseable {key}')
            continue
        broken = [index for index in range(1, len(stamps)) if stamps[index] > stamps[index - 1]]
        if broken:
            record('FAIL', f'{label} order', f'increases at positions {broken[:5]}')
        else:
            record('PASS', f'{label} order is newest first')


def check_cursor_consistency(page_items, cursor_items):
    print('\n=== cursor vs page consistency ===')
    cursor_uniques = [item['page_unique'] for item in cursor_items]
    page_uniques = {item['page_unique'] for item in page_items}
    if len(cursor_uniques) != len(set(cursor_uniques)):
        record('FAIL', 'cursor crawl has no duplicates', f'{len(cursor_uniques) - len(set(cursor_uniques))} duplicates')
    else:
        record('PASS', 'cursor crawl has no duplicates')
    missing = page_uniques - set(cursor_uniques)
    extra = set(cursor_uniques) - page_uniques
    if missing or extra:
        record('FAIL', 'cursor set equals page set', f'missing={sorted(missing)[:5]} extra={sorted(extra)[:5]}')
    else:
        record('PASS', 'cursor set equals page set')


def check_single_product(items):
    print('\n=== single product requests ===')
    by_unique = {item['page_unique']: item for item in items}
    by_group = defaultdict(list)
    for item in items:
        by_group[item.get('product_group_id')].append(item)

    uniques = list(by_unique)
    for start in range(0, len(uniques), 50):
        chunk = uniques[start : start + 50]
        response = call({'page_uniques': chunk})
        data = body_of(response)
        if response.status_code != 200 or not validate_envelope(data, f'page_uniques chunk {start}', expect_page=1):
            flag('single.uniques_http', f'chunk {start}', f'status {response.status_code}')
            continue
        returned = {item['page_unique']: item for item in data['products']}
        if set(returned) != set(chunk):
            flag('single.uniques_complete', f'chunk {start}', f'missing {sorted(set(chunk) - set(returned))[:5]}')
        for unique, item in returned.items():
            if item != by_unique.get(unique):
                flag('single.uniques_equal_list_item', unique, 'differs from list item')
        if data.get('total') != len(data['products']) or data.get('max_pages') != 1:
            flag(
                'single.uniques_envelope',
                f'chunk {start}',
                f'total={data.get("total")} max_pages={data.get("max_pages")}',
            )
    flush_rule('single.uniques_http', 'page_uniques requests succeed')
    flush_rule('single.uniques_complete', 'page_uniques returns every requested product')
    flush_rule('single.uniques_equal_list_item', 'page_uniques item equals list item (full data)')
    flush_rule('single.uniques_envelope', 'page_uniques envelope total/max_pages')

    for unique, item in by_unique.items():
        response = call({'page_urls': [item['page_url']]})
        data = body_of(response)
        if response.status_code != 200 or not isinstance(data, dict):
            flag('single.urls_http', unique, f'status {response.status_code}')
            continue
        returned = [entry for entry in data.get('products', []) if entry.get('page_unique') == unique]
        if len(returned) != 1:
            flag('single.urls_found', unique, f'not returned for {item["page_url"]}')
        elif returned[0] != item:
            flag('single.urls_equal_list_item', unique, 'differs from list item')
    flush_rule('single.urls_http', 'page_urls requests succeed')
    flush_rule('single.urls_found', 'page_urls returns the product for every page_url in the feed')
    flush_rule('single.urls_equal_list_item', 'page_urls item equals list item (full data)')

    for group, group_items in by_group.items():
        sample = group_items[0]['page_url'].split('?')[0]
        variants_by_form = {
            'slug only with slash': sample,
            'slug only without slash': sample.rstrip('/'),
            'other host and prefix': re.sub(r'^https?://[^/]+(/store)?', 'https://example.com', sample),
        }
        expected = {item['page_unique'] for item in group_items}
        for form, url in variants_by_form.items():
            data = body_of(call({'page_urls': [url]})) or {}
            got = {entry['page_unique'] for entry in data.get('products', [])}
            if got != expected:
                flag(
                    'single.urls_slug_returns_all_variants',
                    f'group {group} ({form})',
                    f'expected {len(expected)} got {len(got)}',
                )
    flush_rule(
        'single.urls_slug_returns_all_variants', 'page_urls without variant returns all variants, any host/prefix/slash'
    )

    for sku in uniques[:5]:
        item = by_unique[sku]
        no_slash = item['page_url'].replace('/?variant=', '?variant=')
        data = body_of(call({'page_urls': [no_slash]})) or {}
        if [entry['page_unique'] for entry in data.get('products', [])] != [sku]:
            flag('single.urls_no_trailing_slash', sku, no_slash)
    flush_rule('single.urls_no_trailing_slash', 'page_urls tolerates missing trailing slash')

    unknown_cases = [
        ('unknown unique', {'page_uniques': ['does-not-exist-000']}),
        ('unknown url', {'page_urls': ['https://adagiostyle.ir/store/products/does-not-exist/?variant=zzz']}),
        ('foreign path url', {'page_urls': ['https://adagiostyle.ir/blog/x']}),
    ]
    for name, body in unknown_cases:
        response = call(body)
        data = body_of(response) or {}
        ok = (
            response.status_code == 200
            and data.get('products') == []
            and data.get('total') == 0
            and data.get('max_pages') == 1
            and data.get('current_page') == 1
        )
        record(
            'PASS' if ok else 'FAIL',
            f'{name} -> empty products envelope',
            '' if ok else f'status {response.status_code} body {data}',
        )

    mixed = body_of(call({'page_uniques': [uniques[0], 'does-not-exist-000']})) or {}
    ok = [entry['page_unique'] for entry in mixed.get('products', [])] == [uniques[0]]
    record('PASS' if ok else 'FAIL', 'mixed known/unknown uniques returns only known')


def check_images(items):
    print('\n=== images (what Torob will download) ===')
    if CHECK_IMAGES_HTTP:
        urls = sorted({url for item in items for url in item.get('image_links', [])})
        record('INFO', 'unique image urls', str(len(urls)))
        for url in urls:
            status, content_type = http_probe(url)
            if status != 200:
                flag('images.http_200', url, f'status {status}')
            elif not content_type.lower().startswith('image/'):
                flag('images.content_type', url, f'content-type {content_type}')
        flush_rule('images.http_200', 'all image urls return 200')
        flush_rule('images.content_type', 'all image urls are image/* content')

    if CHECK_IMAGE_SIZE:
        seen = set()
        for variant in base_queryset():
            product = variant.product
            if product.pk in seen:
                continue
            seen.add(product.pk)
            for index, image in enumerate(product.torob_gallery):
                try:
                    width, height = image.image.width, image.image.height
                except Exception as exc:
                    flag('images.readable', f'{product.slug} #{index}', type(exc).__name__)
                    continue
                smallest = min(width, height)
                subject = f'{product.slug} #{index} {width}x{height}'
                if smallest < 600:
                    flag('images.min_600', subject, 'will NOT be displayed by Torob')
                elif smallest < 900:
                    flag('images.min_900', subject, 'below recommended 900x900', 'WARN')
        flush_rule('images.readable', 'image files readable for size check')
        flush_rule('images.min_600', 'no image below 600x600 (hard limit)')
        flush_rule('images.min_900', 'no image below 900x900 (recommended)')


def check_page_urls_http(items):
    print('\n=== page_url reachability ===')
    if not CHECK_PAGE_URLS_HTTP:
        return
    for url in sorted({item['page_url'] for item in items}):
        status, content_type = http_probe(url, 'GET')
        if status != 200:
            flag('pages.http_200', url, f'status {status}')
        elif 'html' not in content_type.lower():
            flag('pages.content_type', url, f'content-type {content_type}', 'WARN')
    flush_rule('pages.http_200', 'all page_url values return 200 (after redirects)')
    flush_rule('pages.content_type', 'all page_url values return HTML')
    record('INFO', 'manual check', 'open 2-3 page_url values in a browser to rule out soft 404 pages returning 200')


def main():
    check_auth()
    with override_settings(DEBUG=True):
        check_request_validation()
        print('\n=== crawling ===')
        items_added = crawl_pages('date_added_desc')
        items_updated = crawl_pages('date_updated_desc')
        cursor_items = crawl_cursor()
        for rule in (
            'crawl.http_200',
            'envelope.is_object',
            'envelope.api_version',
            'envelope.required_keys',
            'envelope.products_list',
            'envelope.current_page',
            'envelope.page_size_max_100',
            'envelope.total_max_pages_int',
            'envelope.max_pages_consistent',
            'envelope.full_pages',
            'envelope.total_matches_items',
            'cursor.http_200',
            'cursor.keys_present',
            'cursor.next_cursor_string',
            'cursor.full_pages',
            'cursor.terminates',
        ):
            flush_rule(rule)
        if not items_added:
            record('FAIL', 'feed is empty or crawl failed', 'cannot continue')
            return
        check_items(items_added)
        check_sort_order(items_added, items_updated)
        check_cursor_consistency(items_added, cursor_items)
        check_single_product(items_added)
        check_images(items_added)
        check_page_urls_http(items_added)


main()

print('\n=== SUMMARY ===')
counts = Counter(level for level, _, _ in checks)
print({level: counts.get(level, 0) for level in ('PASS', 'FAIL', 'WARN', 'INFO')})
for level in ('FAIL', 'WARN'):
    for found_level, name, message in checks:
        if found_level == level:
            print(f'{level}: {name} :: {message}')
print('VERDICT:', 'READY' if not counts.get('FAIL') else 'NOT READY - fix FAIL items')
