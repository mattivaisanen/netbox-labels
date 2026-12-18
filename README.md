# netbox-labels

A NetBox plugin for making physical labels for the things NetBox keeps
track of. You design a label once, as a template, and print it for any
number of objects. Each label is filled in from the object's own data, and
can carry a QR code that opens the object's page in NetBox when scanned.

Use it to label equipment, racks, rooms, circuits or anything else in
NetBox, on a label printer or on sheets.

## What it does

- **Label templates** of any size and shape (square, wide strips, tall
  tags), each for the object types you pick.
- **A visual editor** on the template page: place texts, the QR code, a
  logo, lines and boxes by dragging. Elements snap to the label's edges,
  its centre, a margin and to each other, and align and space evenly with
  one click.
- **Texts with fields** such as `{name}`, `{serial}` or `{site.name}`,
  filled in per object and shrunk to fit their box. A text whose fields are
  all empty is left off the label.
- **Short QR codes**: the link is written without `https://`, `www.` and
  the trailing slash, so the code has fewer, larger dots and scans more
  easily from small labels.
- **Logos** uploaded once (PNG, JPEG, WebP or SVG) and picked per template.
- **Print label** on every object page and **Print labels** above every
  object list, for the object types a template is for.
- **Download SVG** of the labels, for printer software or a vector
  editor.
- **Bulk Print**: labels for every device that matches, such as all
  switches at one site.
- Templates without a QR code, for plain text labels.
- REST API for templates and logos.

## Requirements

- NetBox 4.7 or later.
- No other plugins or Python packages.

## Installation

Install into NetBox's Python environment:

```bash
pip install git+https://github.com/mattivaisanen/netbox-labels.git
```

Enable it in `configuration.py`, with NetBox's address for the QR codes:

```python
PLUGINS = ['netbox_labels']
PLUGINS_CONFIG = {
    'netbox_labels': {
        'netbox_url': 'https://netbox.example.com',
    },
}
```

Apply the database changes and restart NetBox:

```bash
cd /opt/netbox/netbox && python manage.py migrate netbox_labels
```

The plugin starts with four example templates under **Labels → Label
Templates**. Give users the `netbox_labels` permissions they need under
**Admin → Permissions**.

## Documentation

- [Installation, upgrading and uninstalling](docs/installation.md)
- [Designing labels](docs/designing.md)
- [Printing](docs/printing.md)
- [Configuration](docs/configuration.md)
- [Developer notes](DEVELOPER.md)
- [Changelog](CHANGELOG.md)

## License

Apache License 2.0, see [LICENSE](LICENSE). Includes QR Code Generator for
JavaScript by Kazuhiko Arase (MIT).
