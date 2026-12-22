"""
Label templates and the logos they print.

Both are NetBoxModels: change log, tags, custom fields, REST API and Event
Rules come with that. PluginSetting is plain bookkeeping for the Settings
page (see plugin_settings.py). A logo is stored in the database as a data: URI, not
as an uploaded file, so it needs no media folder, travels with a database
backup and shows up the same on every NetBox server.
"""
import math
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from netbox.models import NetBoxModel

from . import layout as layout_module

# Label sizes the editor and form accept, in millimetres.
MIN_SIZE, MAX_SIZE = Decimal('5'), Decimal('500')


class LabelLogo(NetBoxModel):
    name = models.CharField(verbose_name=_('name'), max_length=100, unique=True)
    description = models.CharField(verbose_name=_('description'), max_length=200, blank=True)
    # "data:image/png;base64,..." (PNG, JPEG, WebP or SVG). Set by the form
    # from an uploaded file; see forms.LabelLogoForm.
    image = models.TextField(verbose_name=_('image'))

    class Meta:
        ordering = ('name',)
        verbose_name = _('label logo')
        verbose_name_plural = _('label logos')

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('plugins:netbox_labels:labellogo', args=[self.pk])

    def clean(self):
        super().clean()
        # Only a new image is checked, so a logo stored under older rules can
        # still get a new name or description.
        if self.pk and LabelLogo.objects.filter(pk=self.pk, image=self.image).exists():
            return
        from . import logos  # reads the settings, which need this module

        mime, content = logos.parse(self.image)
        if mime is None:
            raise ValidationError({'image': _('The image must be a data:image/ URI.')})
        try:
            logos.check(mime, content)
        except ValidationError as error:
            raise ValidationError({'image': error.messages})

    @property
    def image_url(self):
        """Address of the image itself. It changes when the logo does, so browsers can cache it."""
        version = int(self.last_updated.timestamp()) if self.last_updated else 0
        return reverse('plugins:netbox_labels:logo_image', args=[self.pk]) + f'?v={version}'


class LabelTemplate(NetBoxModel):
    name = models.CharField(verbose_name=_('name'), max_length=100, unique=True)
    description = models.CharField(verbose_name=_('description'), max_length=200, blank=True)
    # The kinds of objects the template prints labels for. The Print Label
    # button on an object's page offers the templates for its type.
    object_types = models.ManyToManyField(
        to='core.ObjectType', related_name='+', blank=True, verbose_name=_('object types'),
        help_text=_('This template can print labels for objects of these types.'),
    )
    width = models.DecimalField(
        verbose_name=_('width (mm)'), max_digits=6, decimal_places=2, default=Decimal('50'),
        validators=[MinValueValidator(MIN_SIZE), MaxValueValidator(MAX_SIZE)],
    )
    height = models.DecimalField(
        verbose_name=_('height (mm)'), max_digits=6, decimal_places=2, default=Decimal('25'),
        validators=[MinValueValidator(MIN_SIZE), MaxValueValidator(MAX_SIZE)],
    )
    logo = models.ForeignKey(
        to=LabelLogo, on_delete=models.SET_NULL, related_name='templates', blank=True, null=True,
        verbose_name=_('logo'), help_text=_('The logo that is printed in the logo element of the layout.'),
    )
    # See layout.py.
    layout = models.JSONField(verbose_name=_('layout'), default=layout_module.empty)
    comments = models.TextField(verbose_name=_('comments'), blank=True)

    class Meta:
        ordering = ('name',)
        verbose_name = _('label template')
        verbose_name_plural = _('label templates')

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('plugins:netbox_labels:labeltemplate', args=[self.pk])

    def clean(self):
        super().clean()
        if self.width and self.height:
            self.layout = layout_module.clean(self.layout, self.width, self.height)

    @property
    def ratio(self):
        """The shape as a ratio of whole numbers, like "2:1", or "" when it has none that short."""
        if not self.width or not self.height:
            return ''
        # Work in tenths of a millimetre so 62 x 29.5 still reduces.
        wide, high = int(self.width * 10), int(self.height * 10)
        divisor = math.gcd(wide, high)
        wide, high = wide // divisor, high // divisor
        return f'{wide}:{high}' if max(wide, high) <= 20 else ''

    @property
    def has_qr(self):
        return layout_module.has_qr(self.layout)

    @property
    def element_count(self):
        return len((self.layout or {}).get('elements', []))


class PluginSetting(models.Model):
    """A setting saved on the Settings page, overriding configuration.py
    until reset. See plugin_settings.py."""
    key = models.CharField(max_length=100, unique=True)
    value = models.JSONField(null=True, blank=True)
    updated = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        to=settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )

    class Meta:
        ordering = ('key',)

    def __str__(self):
        return self.key

    def get_absolute_url(self):
        return reverse('plugins:netbox_labels:settings')
