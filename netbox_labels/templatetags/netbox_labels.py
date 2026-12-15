from django import template
from django.urls import reverse

from .. import NetBoxLabelsConfig

register = template.Library()


@register.simple_tag
def label_asset(name):
    """Address of one of the plugin's own JS or CSS files (see assets.py)."""
    return reverse('plugins:netbox_labels:asset', args=[name]) + f'?v={NetBoxLabelsConfig.version}'
