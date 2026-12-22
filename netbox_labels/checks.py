"""
Warns about wrong values in PLUGINS_CONFIG['netbox_labels'].

Django runs this with manage.py commands such as migrate, not when the web
server starts, so plugin_settings.py also falls back to a usable value.
No database queries.
"""
from django.apps import apps
from django.core.checks import Warning, register

from netbox.plugins.utils import get_plugin_config

PLUGIN = 'netbox_labels'


def _models_exist(value):
    """Whether `value` is a list (or comma separated text) of installed models."""
    from .plugin_settings import model_labels

    if not isinstance(value, (str, list, tuple, set)):
        return False
    try:
        return all(apps.get_model(label) for label in model_labels(value))
    except (LookupError, ValueError):
        return False


def _is_bool(value):
    return isinstance(value, bool)


# Setting -> (test for a right value, what it should be).
RULES = {
    'netbox_url': (lambda value: isinstance(value, str), "text, such as 'https://netbox.example.com'"),
    'qr_strip_scheme': (lambda value: value is None or _is_bool(value), 'True or False'),
    'qr_strip_www': (_is_bool, 'True or False'),
    'qr_strip_trailing_slash': (_is_bool, 'True or False'),
    'qr_error_correction': (lambda value: value in ('L', 'M', 'Q', 'H'), "'L', 'M', 'Q' or 'H'"),
    'button_models': (_models_exist, "a list of object types, such as ['dcim.device']"),
    'max_logo_kb': (
        lambda value: isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0,
        'a number above 0',
    ),
}


@register()
def check_settings(app_configs, **kwargs):
    return [
        Warning(f"PLUGINS_CONFIG['{PLUGIN}']['{name}'] must be {expected}.", id=f'{PLUGIN}.W{number:03}')
        for number, (name, (is_right, expected)) in enumerate(RULES.items(), start=1)
        if not is_right(get_plugin_config(PLUGIN, name))
    ]
