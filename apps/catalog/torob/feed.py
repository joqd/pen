import math
from urllib.parse import parse_qs, unquote, urlparse

from django.conf import settings
from django.db.models import Prefetch
from django.db.models.functions import Greatest
from django.utils import timezone

from apps.catalog.models import ProductImage, ProductStatus, ProductVariant, SizeAttribute

API_VERSION = 'torob_api_v3'
UNISEX_SUFFIX = ' یونیسکس'
PAGE_SIZE = 100
CURSOR_SORTS = ('product_id_desc', 'desc_id_product')
PAGE_SORT_ORDERINGS = {
    'date_added_desc': ('-created_at', '-id'),
    'desc_added_date': ('-created_at', '-id'),
    'desc_updated_date': ('-last_updated', '-id'),
    'date_updated_desc': ('-last_updated', '-id'),
}


class TorobRequestError(Exception):
    pass


def site_base_url():
    return (getattr(settings, 'BASE_SITE_URL', None) or settings.SITE_URL).rstrip('/')


def media_base_from_request(request):
    forwarded = request.headers.get('X-Forwarded-Proto', '').split(',')[0].strip()
    scheme = forwarded or request.scheme
    return f'{scheme}://{request.get_host()}'


def parse_request_body(data):
    if not isinstance(data, dict) or not data:
        raise TorobRequestError('Request body must be a non-empty JSON object.')

    keys = set(data)

    if keys == {'page_urls'} or keys == {'page_uniques'}:
        field = next(iter(keys))
        values = data[field]
        if not isinstance(values, list) or not values or not all(isinstance(v, str) and v.strip() for v in values):
            raise TorobRequestError(f'{field} must be a non-empty list of strings.')
        return {'mode': field, 'values': values}

    if 'page' in keys and 'sort' not in keys:
        raise TorobRequestError('sort parameter is not provided')

    if keys == {'page', 'sort'}:
        page = data['page']
        if type(page) is not int or page < 1:
            raise TorobRequestError('page must be an integer greater than or equal to 1.')
        if data['sort'] not in PAGE_SORT_ORDERINGS:
            raise TorobRequestError(f'sort must be one of: {", ".join(PAGE_SORT_ORDERINGS)}.')
        return {'mode': 'page', 'page': page, 'sort': data['sort']}

    if keys == {'sort'} or keys == {'sort', 'cursor'}:
        if data['sort'] not in CURSOR_SORTS:
            raise TorobRequestError(f'sort must be one of: {", ".join(CURSOR_SORTS)}.')
        cursor = data['cursor'] if 'cursor' in data else None
        if cursor is not None and (not isinstance(cursor, str) or not cursor.isdigit()):
            raise TorobRequestError('cursor must be a numeric string.')
        return {'mode': 'cursor', 'cursor': cursor}

    raise TorobRequestError(
        'Invalid parameter combination. Send exactly one of: page_urls, page_uniques, page+sort, or sort(+cursor).'
    )


def base_queryset():
    gallery = ProductImage.objects.filter(media_kind=ProductImage.MediaKind.GALLERY).order_by(
        '-is_primary', 'sort_order', 'id'
    )
    return (
        ProductVariant.objects.filter(is_active=True, product__status=ProductStatus.ACTIVE)
        .select_related('product', 'product__category', 'size')
        .prefetch_related(
            'product__translations',
            'product__category__translations',
            Prefetch('product__images', queryset=gallery, to_attr='torob_gallery'),
            Prefetch('size__attributes', queryset=SizeAttribute.objects.order_by('sort_order', 'id')),
        )
        .annotate(last_updated=Greatest('updated_at', 'product__updated_at'))
    )


def product_page_url(product, variant):
    return f'{site_base_url()}/products/{product.slug}/?variant={variant.sku}'


def _absolute(url, media_base):
    if url.startswith(('http://', 'https://')):
        return url
    return f'{media_base.rstrip("/")}{url}'


def serialize_variant(variant, media_base=None):
    price = variant.price
    if price is None:
        return None

    media_base = media_base or site_base_url()
    product = variant.product
    compare_price = variant.compare_price
    available = variant.available_stock > 0
    current_price = int(price) if available else 0
    old_price = int(compare_price) if available and compare_price is not None and compare_price > price else None

    return {
        'page_unique': variant.sku,
        'page_url': product_page_url(product, variant),
        'product_group_id': str(product.pk),
        'title': product.title[: 500 - len(UNISEX_SUFFIX)] + UNISEX_SUFFIX,
        'subtitle': None,
        'current_price': current_price,
        'old_price': old_price,
        'availability': available,
        'category_name': product.category.title[:200] if product.category else None,
        'image_links': [_absolute(image.image.url, media_base) for image in product.torob_gallery if image.image],
        'short_desc': product.short_description[:500] or None,
        'spec': {attribute.key: attribute.value for attribute in variant.size.attributes.all()},
        'guarantee': None,
        'date_added': timezone.localtime(variant.created_at).isoformat(),
        'date_updated': timezone.localtime(variant.last_updated).isoformat(),
    }


def _serialize_all(variants, media_base):
    items = (serialize_variant(variant, media_base) for variant in variants)
    return [item for item in items if item is not None]


def parse_page_url(url):
    parsed = urlparse(url.strip())
    parts = [unquote(part) for part in parsed.path.split('/') if part]
    if len(parts) < 2 or parts[-2] != 'products':
        return None
    variant_values = parse_qs(parsed.query).get('variant')
    sku = variant_values[0] if variant_values else None
    return parts[-1], sku


def fetch_by_uniques(skus, media_base):
    unique_skus = list(dict.fromkeys(skus))
    items = {
        item['page_unique']: item for item in _serialize_all(base_queryset().filter(sku__in=unique_skus), media_base)
    }
    return [items[sku] for sku in unique_skus if sku in items]


def fetch_by_urls(urls, media_base):
    unique_urls = list(dict.fromkeys(urls))
    parsed = {url: parse_page_url(url) for url in unique_urls}
    slugs = {value[0] for value in parsed.values() if value}
    if not slugs:
        return []

    variants_by_slug = {}
    for variant in base_queryset().filter(product__slug__in=slugs).order_by('id'):
        variants_by_slug.setdefault(variant.product.slug, []).append(variant)

    items = []
    seen = set()
    for url in unique_urls:
        value = parsed[url]
        if not value:
            continue
        slug, sku = value
        for variant in variants_by_slug.get(slug, []):
            if sku is not None and variant.sku != sku:
                continue
            if variant.pk in seen:
                continue
            seen.add(variant.pk)
            item = serialize_variant(variant, media_base)
            if item is not None:
                items.append(item)
    return items


def fetch_page(page, sort, media_base):
    queryset = base_queryset().order_by(*PAGE_SORT_ORDERINGS[sort])
    total = queryset.count()
    start = (page - 1) * PAGE_SIZE
    return {
        'api_version': API_VERSION,
        'current_page': page,
        'total': total,
        'max_pages': max(1, math.ceil(total / PAGE_SIZE)),
        'products': _serialize_all(queryset[start : start + PAGE_SIZE], media_base),
    }


def fetch_cursor(cursor, media_base):
    queryset = base_queryset().order_by('-id')
    if cursor is not None:
        queryset = queryset.filter(id__lt=int(cursor))

    variants = list(queryset[: PAGE_SIZE + 1])
    has_more = len(variants) > PAGE_SIZE
    page_variants = variants[:PAGE_SIZE]

    return {
        'api_version': API_VERSION,
        'total': None,
        'max_pages': None,
        'next_cursor': str(page_variants[-1].id) if has_more else None,
        'products': _serialize_all(page_variants, media_base),
    }


def build_payload(params, media_base):
    mode = params['mode']

    if mode in ('page_uniques', 'page_urls'):
        if mode == 'page_uniques':
            products = fetch_by_uniques(params['values'], media_base)
        else:
            products = fetch_by_urls(params['values'], media_base)
        return {
            'api_version': API_VERSION,
            'current_page': 1,
            'total': len(products),
            'max_pages': 1,
            'products': products,
        }

    if mode == 'page':
        return fetch_page(params['page'], params['sort'], media_base)

    return fetch_cursor(params['cursor'], media_base)
