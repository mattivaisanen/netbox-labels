"""
Logo images: which files are accepted, and reading them back.

A logo is stored as a data: URI. The same checks run for files uploaded in
the web form and for images sent to the REST API (LabelLogo.clean()).
"""
import base64
import binascii
import re
from urllib.parse import unquote_to_bytes

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from .plugin_settings import max_logo_kb

# Accepted MIME type -> name, and how its files start (checked, so a renamed
# file of another kind is refused).
TYPES = {
    'image/png': ('PNG', (b'\x89PNG',)),
    'image/jpeg': ('JPEG', (b'\xff\xd8\xff',)),
    'image/webp': ('WebP', (b'RIFF',)),
    'image/svg+xml': ('SVG', (b'<?xml', b'<svg', b'\xef\xbb\xbf<')),
}
EXTENSIONS = {
    'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'webp': 'image/webp', 'svg': 'image/svg+xml',
}

# data:image/png;base64,... or data:image/svg+xml;charset=utf-8,%3Csvg...
DATA_URI = re.compile(r'data:([\w.+-]+/[\w.+-]+)((?:;[^;,]*)*),(.*)', re.DOTALL)


def to_data_uri(mime, content):
    return f'data:{mime};base64,{base64.b64encode(content).decode()}'


def parse(image):
    """(MIME type, bytes) of a data: URI, or (None, b'') when it is not one."""
    match = DATA_URI.fullmatch(image or '')
    if match is None:
        return None, b''
    mime, parameters, data = match.groups()
    if not parameters.lower().endswith(';base64'):
        return mime.lower(), unquote_to_bytes(data)
    try:
        return mime.lower(), base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        return None, b''


def check_size(size):
    limit = max_logo_kb()
    if size > limit * 1024:
        raise ValidationError(_('The file is larger than {kb} kB.').format(kb=limit))


def check(mime, content):
    """Raises ValidationError unless `content` is an image file of an accepted type and size."""
    if mime not in TYPES:
        raise ValidationError(_('The file must be a PNG, JPEG, WebP or SVG image.'))
    check_size(len(content))
    kind, signatures = TYPES[mime]
    if content[:200].lstrip().startswith(signatures):
        return
    # An SVG file may start with a comment.
    if mime == 'image/svg+xml' and b'<svg' in content[:2000]:
        return
    raise ValidationError(_('The file is not a valid {kind} image.').format(kind=kind))
