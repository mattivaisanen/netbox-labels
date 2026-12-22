"""
Fills in the {placeholders} of label texts, and builds the QR code text.

A placeholder names a field of the object, and can follow relations with
dots: {name}, {serial}, {site.name}, {device_type.manufacturer},
{rack.location.name}. A few names are not fields:

    {object}       the object as NetBox shows it (its display name)
    {type}         the object type, e.g. "Device"
    {id}           the object's ID
    {url}          the address in the QR code
    {cf.<name>}    a custom field
    {tags}         the object's tags, comma separated

A custom field prints what its page shows: the label of a choice, the name
of an object. {primary_ip} is the IPv4 or IPv6 address NetBox prefers.

IP addresses print without their mask: {primary_ip} is "10.0.0.1", not
"10.0.0.1/24". Prefixes keep theirs.

Only model fields are followed, never methods or private attributes. Related
objects are read with the permissions of the user making the request: one
they may not view prints as empty text, as does a placeholder that names
nothing.

Text in square brackets between two placeholders is a separator that only
prints when there is a value on both sides of it:

    {asset_tag}[ | ]{serial}   ->  "AT-1 | SN123", "AT-1" or "SN123"

Separators chain, so {a}[, ]{b}[, ]{c} joins whichever values are there.
Brackets anywhere else are printed as typed.
"""
import re
from collections import defaultdict
from decimal import Decimal

from django.core.exceptions import FieldDoesNotExist
from django.db import models
from django.urls import NoReverseMatch

from extras.choices import CustomFieldTypeChoices

# Placeholders joined by [separators], {a}[ | ]{b}[, ]{c}, or a lone placeholder.
# Both are filled in one pass, so a value that contains braces is never read again.
FIELDS = re.compile(r'\{[A-Za-z0-9_.]+\}(?:\[[^\[\]{}]*\]\{[A-Za-z0-9_.]+\})*')
FIELDS_PART = re.compile(r'\[([^\[\]{}]*)\]|\{([A-Za-z0-9_.]+)\}')

# The names inside braces, with or without separators.
NAME = re.compile(r'\{([A-Za-z0-9_.]+)\}')

# Relations followed at most this deep: {rack.location.site.region.name}.
MAX_DEPTH = 5

# Fields never printed, whatever the object: hashes, keys and the like.
SECRET = re.compile(r'password|secret|token|key|hash|psk|plaintext|digest', re.IGNORECASE)

# Related models NetBox shows to everyone who may view the object itself:
# its tags, and the object types that say what a relation points to.
ALWAYS_VIEWABLE = ('extras.tag', 'contenttypes.contenttype', 'core.objecttype')

# Attribute on the request that remembers which related objects may be viewed,
# so a print job checks a site shared by all its labels only once.
_MEMO_ATTR = '_netbox_labels_viewable'


def setting(name):
    """A setting in effect: saved on the Settings page, else configuration.py."""
    from .plugin_settings import get_setting  # imports the models

    return get_setting(name)


def qr_text(obj, request=None):
    """
    The text of the object's QR code: the address of its page in NetBox,
    as short as the settings allow. "https://www.netbox.example.com/dcim/devices/7/"
    becomes "netbox.example.com/dcim/devices/7".
    """
    base = (setting('netbox_url') or '').strip()
    if not base and request is not None:
        base = request.build_absolute_uri('/')
    try:
        path = obj.get_absolute_url()
    except NoReverseMatch:
        return ''  # Its type has no page to link to.
    return shorten(base.rstrip('/') + path)


def shorten(address):
    """Drops the parts of an address a browser fills in by itself."""
    if setting('qr_strip_scheme'):
        address = re.sub(r'^https?://', '', address, flags=re.IGNORECASE)
    if setting('qr_strip_www'):
        address = re.sub(r'^((?:https?://)?)www\.', r'\1', address, flags=re.IGNORECASE)
    if setting('qr_strip_trailing_slash') and address.endswith('/') and address.count('/') > 1:
        address = address.rstrip('/')
    return address


def _is_ip_address(obj):
    """True for NetBox's IP address model (ipam.IPAddress)."""
    return isinstance(obj, models.Model) and obj._meta.label_lower == 'ipam.ipaddress'


def _without_mask(address):
    """"10.0.0.1/24" as "10.0.0.1"; the address field is a netaddr IPNetwork."""
    ip = getattr(address, 'ip', None)
    return str(ip) if ip is not None else str(address).split('/')[0]


def _text(value):
    """A field value as label text."""
    if value is None:
        return ''
    if _is_ip_address(value):
        return _without_mask(value.address)
    if isinstance(value, bool):
        return 'Yes' if value else 'No'
    if isinstance(value, (Decimal, float)) and value % 1 == 0:
        return str(int(value))  # Rack position 12.0 is "12".
    if isinstance(value, (list, tuple)):
        return ', '.join(_text(item) for item in value)
    return str(value)


def _viewable(queryset, request):
    """The objects in `queryset` the request's user may view; none without a request."""
    meta = queryset.model._meta
    if meta.label_lower in ALWAYS_VIEWABLE:
        return queryset
    user = getattr(request, 'user', None)
    if hasattr(queryset, 'restrict'):
        return queryset.restrict(user, 'view')
    # Models outside NetBox's object permissions, such as sessions.
    return queryset.none()


def _memo(request):
    """{(model, pk): whether the user may view it}, kept on the request."""
    memo = getattr(request, _MEMO_ATTR, None)
    if memo is None:
        memo = {}
        if request is not None:
            setattr(request, _MEMO_ATTR, memo)
    return memo


def _may_view(obj, request):
    """Whether the request's user may view the related object `obj`."""
    memo = _memo(request)
    key = (obj._meta.label_lower, obj.pk)
    if key not in memo:
        memo[key] = _viewable(type(obj)._default_manager.filter(pk=obj.pk), request).exists()
    return memo[key]


def _has_primary_ip(model):
    """
    Whether {primary_ip} works on `model` (a class or an object). Devices and
    virtual machines compute it from their primary_ip4 and primary_ip6 fields.
    """
    return hasattr(model, 'primary_ip') and any(field.name == 'primary_ip4' for field in model._meta.get_fields())


def _custom_field_value(obj, name, request=None):
    """The custom field `name` of `obj` as NetBox shows it, or None when there is none."""
    field = next((field for field in getattr(obj, 'custom_fields', ()) if field.name == name), None)
    value = obj.custom_field_data.get(name) if field is not None else None
    if value is None:
        return None
    if field.type in (CustomFieldTypeChoices.TYPE_OBJECT, CustomFieldTypeChoices.TYPE_MULTIOBJECT):
        model = field.related_object_type.model_class()
        if model is None:
            return None  # Its plugin is no longer installed.
        pks = value if isinstance(value, list) else [value]
        return list(_viewable(model._default_manager.filter(pk__in=pks), request))
    if field.type == CustomFieldTypeChoices.TYPE_SELECT:
        return field.get_choice_label(value)
    if field.type == CustomFieldTypeChoices.TYPE_MULTISELECT:
        return [field.get_choice_label(item) for item in value]
    return value


def _field_value(obj, name, request=None):
    """
    The value of the model field `name` on `obj`: a related object for a
    foreign key, a comma separated list for a many-to-many field, the label
    of a choice. None when `name` is not a field, or when it leads to an
    object the user may not view.
    """
    if name == 'primary_ip' and _has_primary_ip(obj):
        address = obj.primary_ip
        return address if address is not None and _may_view(address, request) else None
    try:
        field = obj._meta.get_field(name)
    except (FieldDoesNotExist, AttributeError):
        return None
    if field.many_to_many or field.one_to_many:
        manager = getattr(obj, field.get_accessor_name() if field.auto_created else name, None)
        if manager is None:
            return None
        return ', '.join(str(item) for item in _viewable(manager.all(), request)[:20])
    if getattr(field, 'choices', None):
        display = getattr(obj, f'get_{name}_display', None)
        if display is not None:
            return display()
    # GenericForeignKey and other virtual fields have no attname but can be read.
    value = getattr(obj, field.name, None)
    if isinstance(value, models.Model) and not _may_view(value, request):
        return None
    return value


def resolve_path(obj, path, request=None):
    """
    The text of one placeholder, e.g. "site.name", for `obj`. The caller has
    checked that the user may view `obj` itself.
    """
    parts = path.split('.')
    if len(parts) > MAX_DEPTH + 1 or any(not part or part.startswith('_') or SECRET.search(part) for part in parts):
        return ''

    head = parts[0]
    if head == 'object' and len(parts) == 1:
        return str(obj)
    if head == 'type' and len(parts) == 1:
        return str(obj._meta.verbose_name).capitalize()
    if head in ('id', 'pk') and len(parts) == 1:
        return str(obj.pk)
    if head == 'url' and len(parts) == 1:
        return qr_text(obj, request)
    if head == 'cf':
        if len(parts) != 2:
            return ''
        return _text(_custom_field_value(obj, parts[1], request))

    value = obj
    for part in parts:
        if not isinstance(value, models.Model):
            return ''
        if part == 'address' and _is_ip_address(value):
            # {primary_ip.address}, or {address} on an IP address's own label.
            return _without_mask(value.address)
        value = _field_value(value, part, request)
        if value is None:
            return ''
    return _text(value)


def resolve(text, obj, request=None):
    """
    `text` with each {placeholder} filled in for `obj`. A text with
    placeholders that all come out empty is empty as a whole, so "S/N {serial}"
    prints nothing for an object without a serial number.
    """
    values = []

    def fill(match):
        # Walk "{a}[sep]{b}[sep]{c}" in order. A separator is held back and
        # only printed once there is a value both before and after it.
        result, separator = '', ''
        for part in FIELDS_PART.finditer(match.group(0)):
            if part.group(2) is None:
                separator = part.group(1)
                continue
            value = resolve_path(obj, part.group(2), request)
            values.append(value)
            if value.strip():
                result += (separator if result else '') + value
        return result

    result = FIELDS.sub(fill, text)
    if values and not any(value.strip() for value in values):
        return ''
    return result


def resolve_many(texts, obj, request=None):
    """{text: filled in text} for each of `texts`, as the renderer takes it."""
    return {text: resolve(text, obj, request) for text in set(texts)}


def blocked(texts):
    """The placeholders in `texts` that never print because of their name, in order."""
    names = [name for text in texts for name in NAME.findall(text)]
    return [name for name in dict.fromkeys(names) if SECRET.search(name)]


def _relations(model, texts):
    """
    The single related objects the placeholders in `texts` pass through, as
    select_related() takes them: {rack.location.name} gives "rack" and
    "rack__location".
    """
    found = []
    for path in dict.fromkeys(name for text in texts for name in NAME.findall(text)):
        parts, current = path.split('.')[:MAX_DEPTH + 1], model
        for depth, part in enumerate(parts, start=1):
            prefix = '__'.join(parts[:depth - 1] + [''])
            if part == 'primary_ip' and _has_primary_ip(current):
                found += [f'{prefix}primary_ip4', f'{prefix}primary_ip6']
                break
            try:
                field = current._meta.get_field(part)
            except FieldDoesNotExist:
                break
            if not field.concrete or not (field.many_to_one or field.one_to_one) or field.related_model is None:
                break
            found.append(prefix + part)
            current = field.related_model
    return list(dict.fromkeys(found))


def load(queryset, texts, request):
    """
    The objects of `queryset` as a list, with everything `texts` print of
    them loaded and checked in a few queries, however many objects there are.
    """
    relations = _relations(queryset.model, texts)
    if relations:
        queryset = queryset.select_related(*relations)
    if any('tags' in NAME.findall(text) for text in texts) and hasattr(queryset.model, 'tags'):
        queryset = queryset.prefetch_related('tags')
    objects = list(queryset)

    # Look up the permissions of all related objects of a kind at once.
    related = defaultdict(set)
    for relation in relations:
        for value in objects:
            for part in relation.split('__'):
                value = getattr(value, part, None)
            if value is not None:
                related[type(value)].add(value.pk)
    memo = _memo(request)
    for model, pks in related.items():
        visible = set(_viewable(model._default_manager.filter(pk__in=pks), request).values_list('pk', flat=True))
        memo.update({(model._meta.label_lower, pk): pk in visible for pk in pks})
    return objects


def suggestions(model):
    """
    Placeholders offered in the editor for a model: its plain fields and the
    names of related objects, most useful first.
    """
    preferred = [
        'name', 'label', 'description', 'serial', 'asset_tag', 'site', 'location', 'rack', 'position', 'role',
        'device_type', 'device_type.manufacturer', 'platform', 'tenant', 'status', 'primary_ip', 'cid', 'provider',
    ]
    names = []
    for field in model._meta.get_fields():
        if field.auto_created or field.name.startswith('_') or field.name in ('custom_field_data', 'id'):
            continue
        if field.many_to_many or field.one_to_many:
            continue
        names.append(field.name)
    if _has_primary_ip(model):
        names.append('primary_ip')
    ordered = [name for name in preferred if name.split('.')[0] in names]
    ordered += sorted(name for name in names if name not in ordered and name not in ('created', 'last_updated'))
    return ['object', 'type', 'id', 'url'] + ordered + ['tags']
