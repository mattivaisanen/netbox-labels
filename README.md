# netbox-labels

A NetBox plugin for making physical labels for the things NetBox keeps
track of: equipment, racks, rooms, circuits and more. It is for anyone who
sticks labels on what they document in NetBox. You design a label once, as
a template, and print it for any number of objects. Each label is filled in
from the object's own data, and can carry a QR code that opens the object's
page in NetBox when scanned.

![The label editor](docs/images/editor.png)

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
- **Short QR codes**: the link is written without `www.` and the trailing
  slash, so the code has fewer, larger dots and scans more easily from small
  labels. It can also leave out `https://`.
- **Logos** uploaded once (PNG, JPEG, WebP or SVG) and picked per template.
- **Print Label** on every object page and **Print Labels** above every
  object list, for the object types a template is for.
- **Download SVG** of the labels, for printer software or a vector
  editor.
- **Bulk Print**: labels for every device, rack, cable or other object that
  matches, such as all racks at one site.
- Templates without a QR code, for plain text labels.
- REST API for templates and logos.

## Requirements

- NetBox 4.7 or later (tested on 4.7.0 and 4.7.7). On an older NetBox the
  plugin is skipped with a warning and NetBox starts without it.
- No other plugins or Python packages.

## Installation

Install into NetBox's Python environment:

```bash
pip install git+https://github.com/mattivaisanen/netbox-labels.git@v0.2.0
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

## Upgrading

Install the new version the same way, run the `migrate` command again and
restart NetBox. Read the [changelog](CHANGELOG.md) first: 0.2.0 changes what
some fields print.

## Uninstalling

Templates, logos and saved settings are deleted by
`python manage.py migrate netbox_labels zero`. See
[Uninstalling](docs/installation.md#uninstalling) for all the steps.

## Documentation

- [Installation, permissions, upgrading and uninstalling](docs/installation.md)
- [Designing labels](docs/designing.md)
- [Printing](docs/printing.md)
- [Configuration](docs/configuration.md)
- [Developer notes](DEVELOPER.md)
- [Changelog](CHANGELOG.md)

## License

Apache License 2.0, see [LICENSE](LICENSE). Includes QR Code Generator for
JavaScript by Kazuhiko Arase (MIT).
