import django_tables2 as tables
from django.utils.translation import gettext_lazy as _

from netbox.tables import NetBoxTable, columns

from .models import LabelLogo, LabelTemplate


class LabelTemplateTable(NetBoxTable):
    name = tables.Column(linkify=True)
    size = tables.TemplateColumn(
        template_code='{{ record.width|floatformat:"-2" }} × {{ record.height|floatformat:"-2" }} mm',
        order_by=('width', 'height'), verbose_name=_('Size'),
    )
    ratio = tables.Column(orderable=False, verbose_name=_('Shape'))
    object_types = columns.ContentTypesColumn(verbose_name=_('Object types'))
    has_qr = columns.BooleanColumn(orderable=False, verbose_name=_('QR code'))
    logo = tables.Column(linkify=True)
    tags = columns.TagColumn(url_name='plugins:netbox_labels:labeltemplate_list')

    class Meta(NetBoxTable.Meta):
        model = LabelTemplate
        fields = (
            'pk', 'id', 'name', 'description', 'size', 'ratio', 'object_types', 'has_qr', 'logo', 'tags',
            'created', 'last_updated',
        )
        default_columns = ('pk', 'name', 'size', 'ratio', 'object_types', 'has_qr', 'logo', 'description')


class LabelLogoTable(NetBoxTable):
    name = tables.Column(linkify=True)
    image = tables.TemplateColumn(
        template_code=(
            '<img src="{{ record.image_url }}" alt="" loading="lazy" style="max-height: 1.5rem; max-width: 6rem;">'
        ),
        orderable=False, verbose_name=_('Image'),
    )
    # Named after the relation, which saved table settings refer to; the number
    # is annotated by the view's queryset.
    templates = columns.LinkedCountColumn(
        accessor='template_count',
        viewname='plugins:netbox_labels:labeltemplate_list', url_params={'logo_id': 'pk'},
        verbose_name=_('Templates'),
    )
    tags = columns.TagColumn(url_name='plugins:netbox_labels:labellogo_list')

    class Meta(NetBoxTable.Meta):
        model = LabelLogo
        fields = ('pk', 'id', 'name', 'image', 'description', 'templates', 'tags', 'created', 'last_updated')
        default_columns = ('pk', 'name', 'image', 'description', 'templates')
