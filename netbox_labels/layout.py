"""
The layout of a label template: what is printed where.

A layout is JSON, edited in the visual editor and stored on the template:

    {"version": 1, "elements": [
        {"id": "a1", "type": "text", "x": 2, "y": 2, "w": 30, "h": 6, "text": "{name}", ...},
        {"id": "b2", "type": "qr", "x": 34, "y": 2, "w": 14, "h": 14},
        ...
    ]}

Positions and sizes are millimetres from the label's top left corner.
Font sizes are points, as in any word processor. clean() checks a layout
from a form or the API and fills in missing keys, so the renderer
(assets/label.js) can rely on every key being there.
"""
import math

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

VERSION = 1

# Element types and the keys each one has besides id, type, x, y, w and h,
# with their defaults.
TYPES = {
    # Text with {placeholders} for the object's fields, see placeholders.py.
    'text': {
        'text': '{name}',
        'font': 'sans',       # sans, condensed, serif or mono
        'size': 10.0,         # points; the largest size when fit is on
        'bold': False,
        'italic': False,
        'upper': False,       # print in capitals
        'align': 'left',      # left, center or right
        'valign': 'middle',   # top, middle or bottom
        'wrap': False,        # break long text over several lines
        'fit': True,          # shrink the text until it fits the box
        'invert': False,      # white text on a black box
    },
    # The QR code to the object's page in NetBox. Always square.
    'qr': {},
    # The template's logo, scaled to fit the box without stretching.
    'logo': {
        'align': 'center',
        'valign': 'middle',
    },
    # A filled bar: a separator line, or a black block.
    'line': {},
    # An outlined rectangle, optionally with round corners.
    'box': {
        'stroke': 0.3,        # line width, mm
        'radius': 0.0,        # corner radius, mm
    },
}

CHOICES = {
    'font': ('sans', 'condensed', 'serif', 'mono'),
    'align': ('left', 'center', 'right'),
    'valign': ('top', 'middle', 'bottom'),
}

# Upper bounds that keep a mistyped number from producing a broken label.
MAX_ELEMENTS = 50
MAX_TEXT = 500
MIN_FONT, MAX_FONT = 2.0, 200.0
DEFAULT_MARGIN = 2.0


def empty():
    return {'version': VERSION, 'margin': DEFAULT_MARGIN, 'elements': []}


def _number(value, name, low=None, high=None):
    try:
        number = round(float(value), 2)
    except (TypeError, ValueError, OverflowError):
        number = None
    # The database cannot store "nan" and "inf", which float() accepts.
    if number is None or not math.isfinite(number):
        raise ValidationError(_('"{name}" must be a number.').format(name=name))
    if low is not None:
        number = max(low, number)
    if high is not None:
        number = min(high, number)
    return number


def _clean_text(value):
    """`value` as text without null characters, which the database refuses."""
    return str(value).replace('\x00', '')


def clean(layout, width, height):
    """
    A checked copy of `layout` for a label of `width` x `height` mm.
    Raises ValidationError on anything the renderer could not draw.
    Elements partly outside the label are kept (they are cut off at the
    edge, which the editor shows); elements entirely outside are dropped.
    """
    if layout in (None, '', {}):
        return empty()
    if not isinstance(layout, dict) or not isinstance(layout.get('elements', []), list):
        raise ValidationError(_('The layout must be an object that contains a list of elements.'))
    elements = layout.get('elements', [])
    if len(elements) > MAX_ELEMENTS:
        raise ValidationError(_('A label can have at most {count} elements.').format(count=MAX_ELEMENTS))

    width, height = float(width or 0), float(height or 0)
    cleaned, seen = [], set()
    for index, element in enumerate(elements, start=1):
        kind = element.get('type') if isinstance(element, dict) else None
        if not isinstance(kind, str) or kind not in TYPES:
            raise ValidationError(_('The type of element {index} is unknown.').format(index=index))

        # A short unique id; the editor uses it to keep track of elements.
        element_id = _clean_text(element.get('id') or f'e{index}')[:20]
        while element_id in seen:
            element_id += 'x'
        seen.add(element_id)

        item = {
            'id': element_id,
            'type': kind,
            'x': _number(element.get('x', 0), 'x', -1000, 1000),
            'y': _number(element.get('y', 0), 'y', -1000, 1000),
            'w': _number(element.get('w', 10), 'w', 0.1, 1000),
            'h': _number(element.get('h', 10), 'h', 0.1, 1000),
        }
        if kind == 'qr':
            # Square, whatever the editor sent.
            item['h'] = item['w'] = min(item['w'], item['h'])

        for key, default in TYPES[kind].items():
            value = element.get(key, default)
            if isinstance(default, bool):
                value = bool(value)
            elif isinstance(default, float):
                value = _number(value, key, 0)
            elif key in CHOICES:
                value = value if value in CHOICES[key] else default
            else:
                value = _clean_text(value)[:MAX_TEXT]
            item[key] = value
        if kind == 'text':
            item['size'] = min(max(item['size'], MIN_FONT), MAX_FONT)

        # Entirely outside the label: nothing would print, so drop it.
        if width and height and (
            item['x'] >= width or item['y'] >= height or item['x'] + item['w'] <= 0 or item['y'] + item['h'] <= 0
        ):
            continue
        cleaned.append(item)

    # The editor's margin guide, mm; it only guides snapping, nothing prints.
    margin = _number(layout.get('margin', DEFAULT_MARGIN), 'margin', 0, 50)
    return {'version': VERSION, 'margin': margin, 'elements': cleaned}


def texts(layout):
    """The text of every text element, for placeholders.resolve_many()."""
    return [element['text'] for element in (layout or {}).get('elements', []) if element.get('type') == 'text']


def has_qr(layout):
    return any(element.get('type') == 'qr' for element in (layout or {}).get('elements', []))
