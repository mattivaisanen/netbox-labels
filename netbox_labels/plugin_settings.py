"""
Plugin settings superusers can change in NetBox (Labels -> Settings).

configuration.py (PLUGINS_CONFIG['netbox_labels']) gives every setting its
value. A value saved on the Settings page overrides it until someone
presses "Use configuration.py" next to it. Saving a value equal to the
configuration.py value removes the override, so the page only stores what
differs.

Saved values are PluginSetting rows, read at most once per web request and
never cached at startup, so a change applies at once in every NetBox
process, without a restart.
"""
from dataclasses import dataclass, field

from django.apps import apps
from django.db import connection, transaction
from django.utils.translation import gettext_lazy as _

from netbox.context import current_request
from netbox.plugins.utils import get_plugin_config

from . import changelog
from .models import PluginSetting

APP = 'netbox_labels'

#: Attribute on the current request that holds this request's saved values.
_MEMO_ATTR = '_netbox_labels_settings'

KIND_BOOL = 'bool'
KIND_CHOICE = 'choice'
KIND_TEXT = 'text'
#: A list of model labels (app_label.model): a list in configuration.py,
#: comma separated text on the Settings page.
KIND_MODELS = 'models'


def model_labels(value):
    """['dcim.device', ...] from a list or comma separated text, lower case,
    without blanks or repeats, in the given order."""
    if isinstance(value, str):
        value = value.split(',')
    labels = []
    for item in value or ():
        label = str(item).strip().lower()
        if label and label not in labels:
            labels.append(label)
    return labels


@dataclass(frozen=True)
class Setting:
    key: str
    label: str
    help_text: str
    kind: str
    choices: tuple = field(default=())

    def normalize(self, value):
        """The value as the plugin uses it, so equal meanings compare equal."""
        if self.kind == KIND_BOOL:
            return value is not False
        if self.kind == KIND_CHOICE:
            keys = [key for key, _label in self.choices]
            value = str(value) if value is not None else None
            return value if value in keys else keys[0]
        if self.kind == KIND_MODELS:
            return ', '.join(model_labels(value))
        return str(value or '').strip()


#: QR error correction levels. The first is the default.
ERROR_CORRECTION_CHOICES = (
    ('L', _('L: smallest code, can be read with up to 7% damage')),
    ('M', _('M: can be read with up to 15% damage')),
    ('Q', _('Q: can be read with up to 25% damage')),
    ('H', _('H: largest code, can be read with up to 30% damage')),
)

SETTINGS = (
    Setting(
        'netbox_url', _('NetBox address'),
        _('The address that users enter to open NetBox, for example https://netbox.example.com. QR codes '
          'link to this address. Leave blank to use the address from which the print page was opened.'),
        KIND_TEXT,
    ),
    Setting(
        'qr_strip_scheme', _('Remove https://'),
        _('A shorter link makes a QR code that is easier to scan. However, some phones then show the link as '
          'plain text, especially for internal names and IP addresses.'),
        KIND_BOOL,
    ),
    Setting(
        'qr_strip_www', _('Remove www.'),
        _('Remove www. from the start of the address.'),
        KIND_BOOL,
    ),
    Setting(
        'qr_strip_trailing_slash', _('Remove the last /'),
        _('The link still works, because NetBox redirects to the full address.'),
        KIND_BOOL,
    ),
    Setting(
        'qr_error_correction', _('Error correction'),
        _('How much of a QR code can be damaged or dirty before it can no longer be read. Higher levels make '
          'larger codes with more dots.'),
        KIND_CHOICE, choices=ERROR_CORRECTION_CHOICES,
    ),
    Setting(
        'button_models', _('Object types with print buttons'),
        _('The pages and lists of these object types show the Print Label buttons. Use the format '
          'app_label.model, separated by commas, for example dcim.device, dcim.rack. Leave blank to show the '
          'buttons for all object types that have a template.'),
        KIND_MODELS,
    ),
)

BY_KEY = {setting.key: setting for setting in SETTINGS}


@dataclass(frozen=True)
class Tab:
    slug: str
    label: str
    keys: tuple
    #: A line shown above the settings, or empty.
    intro: str = ''


#: The Settings page tabs, in order. Each tab saves only its own settings.
TABS = (
    Tab('qr', _('QR Codes'), (
        'netbox_url', 'qr_strip_scheme', 'qr_strip_www', 'qr_strip_trailing_slash', 'qr_error_correction',
    ), _('Changes apply to all labels that you print from now on. Labels that are already printed do not '
         'change.')),
    Tab('buttons', _('Print Buttons'), ('button_models',)),
)

TAB_BY_SLUG = {tab.slug: tab for tab in TABS}

#: A PluginSetting row that migration 0003 leaves on installs made with 0.2.0
#: or later. Without it, QR codes leave out https:// as they did before.
NEW_INSTALL = 'installed_since_0_2_0'

#: Whether the PluginSetting table exists yet (code can run before `migrate`).
_table_ready = False


def config_value(key, default=None):
    """The configuration.py value (or the plugin default)."""
    value = get_plugin_config(APP, key, default)
    return plugin_default(key) if value is None and key == 'qr_strip_scheme' else value


def _load():
    global _table_ready
    if not _table_ready:
        if PluginSetting._meta.db_table not in connection.introspection.table_names():
            return {}
        _table_ready = True
    return dict(PluginSetting.objects.filter(key__in=[*BY_KEY, NEW_INSTALL]).values_list('key', 'value'))


def saved_values():
    """{key: value} saved on the Settings page, read once per request."""
    request = current_request.get()
    memo = getattr(request, _MEMO_ATTR, None) if request is not None else None
    if memo is not None:
        return memo
    values = _load()
    if request is not None:
        try:
            setattr(request, _MEMO_ATTR, values)
        except AttributeError:
            pass
    return values


def forget_request_values():
    request = current_request.get()
    if request is not None and hasattr(request, _MEMO_ATTR):
        delattr(request, _MEMO_ATTR)


def get_setting(key, default=None):
    """The value in effect: saved on the Settings page, else configuration.py,
    else the plugin default."""
    if key in BY_KEY:
        saved = saved_values()
        if key in saved:
            return saved[key]
        # A wrong value in configuration.py becomes a usable one; see checks.py.
        return BY_KEY[key].normalize(config_value(key, default))
    return config_value(key, default)


def max_logo_kb():
    """The largest logo accepted, in kilobytes; the default when set to nonsense."""
    value = config_value('max_logo_kb')
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        return plugin_default('max_logo_kb')
    return int(value)


def plugin_default(key):
    """The plugin's own default (default_settings in __init__.py)."""
    if key == 'qr_strip_scheme':
        return NEW_INSTALL not in saved_values()
    return apps.get_app_config(APP).default_settings.get(key)


def source(key):
    """Where the value in effect comes from: 'saved', 'config' or 'default'."""
    if key in saved_values():
        return 'saved'
    setting = BY_KEY[key]
    if setting.normalize(config_value(key)) == setting.normalize(plugin_default(key)):
        return 'default'
    return 'config'


def save(key, value, user=None):
    """Store `value`, or drop the saved value when it means the same as
    configuration.py's. Returns True if a value is now saved."""
    setting = BY_KEY[key]
    if setting.normalize(value) == setting.normalize(config_value(key)):
        reset(key, user=user)
        return False
    before = PluginSetting.objects.filter(key=key).first()
    if before is not None and before.value == value:
        return True  # Unchanged: keep who saved it and when, and log nothing.
    with transaction.atomic():
        row, _created = PluginSetting.objects.update_or_create(key=key, defaults={'value': value, 'updated_by': user})
        changelog.record(row, user, before=before.value if before else None, after=value, created=before is None)
    forget_request_values()
    return True


def reset(key, user=None):
    """Go back to the configuration.py value."""
    with transaction.atomic():
        row = PluginSetting.objects.filter(key=key).first()
        if row is not None:
            changelog.record(row, user, before=row.value, after=None)
            row.delete()
    forget_request_values()
    return row is not None
