"""
NetBox plugin for designing and printing labels for NetBox objects: device
and asset tags with a QR code that opens the object in NetBox, and plain
text labels for patch panels, switches and anything else. See README.md
and docs/.
"""
from netbox.plugins import PluginConfig


class NetBoxLabelsConfig(PluginConfig):
    name = 'netbox_labels'
    verbose_name = 'Labels'
    description = (
        'Design label templates in a visual editor and print labels, with or without QR codes, '
        'for any NetBox object.'
    )
    version = '0.2.0'
    author = 'Matti'
    base_url = 'labels'
    # The oldest NetBox release the tests run on.
    min_version = '4.7.0'

    default_settings = {
        # NetBox's address as people reach it (e.g. 'https://netbox.example.com').
        # The QR code is built from it. Empty: the address of the request that
        # opens the print page.
        'netbox_url': '',
        # Shorter QR codes. A shorter text gives a smaller QR code with
        # bigger dots, which scans more reliably on a small label.
        # Drop https:// and http://. None: only on installs from before
        # 0.2.0, so that their labels keep the same codes.
        'qr_strip_scheme': None,
        'qr_strip_www': True,            # drop a leading www.
        'qr_strip_trailing_slash': True,  # NetBox redirects /devices/7 to /devices/7/
        # QR error correction: L (7 %), M (15 %), Q (25 %) or H (30 %). L
        # gives the smallest code; pick M or higher for labels that get
        # scratched or dirty.
        'qr_error_correction': 'L',
        # Object types (app_label.model) whose pages and lists get the Print
        # label button. Empty: every object type some template is for.
        'button_models': [],
        # The largest logo file accepted, in kilobytes.
        'max_logo_kb': 512,
    }

    template_extensions = 'template_content.template_extensions'
    menu = 'navigation.menu'

    def ready(self):
        super().ready()
        from django.db.models.signals import post_migrate

        from . import checks  # noqa: F401  (registers the settings check)
        from .starter_types import link_missing_types

        post_migrate.connect(link_missing_types, sender=self, dispatch_uid='netbox_labels_starter_types')


config = NetBoxLabelsConfig
