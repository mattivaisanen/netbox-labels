"""
Serves the JavaScript and CSS (label.js, download.js, editor.js, editor.css, qrcode.js)
from the plugin's own folder.

They are not Django static files on purpose: static files only reach the
web server after `collectstatic`, which a plugin installed or updated in a
container often never gets. Served from here, a restart is all an update
needs. Browsers cache them; a fingerprint of the file in the address makes
them load again when the file has changed.

Vendored: qrcode.js is "QR Code Generator for JavaScript" 2.0.4 by
Kazuhiko Arase, unchanged (MIT, see LICENSE-qrcode-generator.txt). The
other files are this plugin's own.
"""
import hashlib
import os
from functools import lru_cache

from django.http import FileResponse, Http404
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

FOLDER = os.path.join(os.path.dirname(__file__), 'assets')
FILES = {
    'qrcode.js': 'text/javascript',
    'label.js': 'text/javascript',
    'download.js': 'text/javascript',
    'editor.js': 'text/javascript',
    'editor.css': 'text/css',
    'print.css': 'text/css',
}


@lru_cache(maxsize=None)
def fingerprint(name):
    """A short hash of the file's content, worked out once per NetBox process."""
    with open(os.path.join(FOLDER, name), 'rb') as file:
        return hashlib.sha256(file.read()).hexdigest()[:12]


@require_GET
@cache_control(public=True, max_age=7 * 24 * 3600)
def asset(request, name):
    if name not in FILES:
        raise Http404()
    return FileResponse(open(os.path.join(FOLDER, name), 'rb'), content_type=FILES[name])
