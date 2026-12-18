import base64
import re

from django import forms
from django.utils.translation import gettext_lazy as _

from core.models import ObjectType
from dcim.choices import DeviceStatusChoices
from dcim.models import Device, DeviceRole, DeviceType, Location, Platform, Rack, Site
from extras.models import Tag
from netbox.forms import NetBoxModelBulkEditForm, NetBoxModelFilterSetForm, NetBoxModelForm, NetBoxModelImportForm
from tenancy.models import Tenant
from utilities.forms.fields import (
    CommentField,
    ContentTypeMultipleChoiceField,
    CSVModelChoiceField,
    CSVMultipleContentTypeField,
    DynamicModelChoiceField,
    DynamicModelMultipleChoiceField,
    JSONField,
    TagFilterField,
)
from utilities.forms.rendering import FieldSet

from . import plugin_settings
from .models import LabelLogo, LabelTemplate

# Accepted logo files: extension -> MIME type, and how each file starts
# (checked, so a renamed file of another kind is refused).
LOGO_TYPES = {
    'png': ('image/png', (b'\x89PNG',)),
    'jpg': ('image/jpeg', (b'\xff\xd8\xff',)),
    'jpeg': ('image/jpeg', (b'\xff\xd8\xff',)),
    'webp': ('image/webp', (b'RIFF',)),
    'svg': ('image/svg+xml', (b'<?xml', b'<svg', b'\xef\xbb\xbf<')),
}


def public_object_types():
    return ObjectType.objects.public().order_by('app_label', 'model')


#
# Label templates
#

class LabelTemplateForm(NetBoxModelForm):
    object_types = ContentTypeMultipleChoiceField(
        queryset=public_object_types(), required=False, label=_('Object types'),
        help_text=_('The kinds of objects this template prints labels for.'),
    )
    logo = DynamicModelChoiceField(queryset=LabelLogo.objects.all(), required=False, label=_('Logo'))
    # Written by the visual editor below the form; never typed by hand.
    layout = JSONField(required=False, widget=forms.HiddenInput)
    comments = CommentField()

    fieldsets = (
        FieldSet('name', 'description', 'object_types', 'logo', 'tags', name=_('Label template')),
    )

    class Meta:
        model = LabelTemplate
        fields = ('name', 'description', 'object_types', 'width', 'height', 'logo', 'layout', 'comments', 'tags')
        # Width and height are set in the editor's toolbar, which keeps
        # these hidden inputs up to date.
        widgets = {'width': forms.HiddenInput, 'height': forms.HiddenInput}


class LabelTemplateFilterForm(NetBoxModelFilterSetForm):
    model = LabelTemplate
    fieldsets = (FieldSet('q', 'filter_id', 'tag', 'object_type_id', 'logo_id'),)
    object_type_id = ContentTypeMultipleChoiceField(
        queryset=public_object_types(), required=False, label=_('Object type'),
    )
    logo_id = DynamicModelChoiceField(queryset=LabelLogo.objects.all(), required=False, label=_('Logo'))
    tag = TagFilterField(model)


class LabelTemplateBulkEditForm(NetBoxModelBulkEditForm):
    model = LabelTemplate
    logo = DynamicModelChoiceField(queryset=LabelLogo.objects.all(), required=False, label=_('Logo'))
    description = forms.CharField(required=False, max_length=200, label=_('Description'))

    fieldsets = (FieldSet('logo', 'description'),)
    nullable_fields = ('logo', 'description')


class LabelTemplateImportForm(NetBoxModelImportForm):
    object_types = CSVMultipleContentTypeField(
        queryset=public_object_types(), required=False, label=_('Object types'),
        help_text=_('One or more object types, such as dcim.device,dcim.rack.'),
    )
    logo = CSVModelChoiceField(
        queryset=LabelLogo.objects.all(), required=False, to_field_name='name', label=_('Logo'),
    )
    layout = JSONField(required=False, label=_('Layout'))

    class Meta:
        model = LabelTemplate
        fields = ('name', 'description', 'object_types', 'width', 'height', 'logo', 'layout', 'comments', 'tags')


#
# Logos
#

class LabelLogoForm(NetBoxModelForm):
    upload = forms.FileField(
        required=False, label=_('Image file'),
        help_text=_('PNG, JPEG, WebP or SVG. SVG and black-and-white images print sharpest.'),
        widget=forms.ClearableFileInput(attrs={'accept': '.png,.jpg,.jpeg,.webp,.svg'}),
    )

    fieldsets = (
        FieldSet('name', 'description', 'upload', 'tags', name=_('Logo')),
    )

    class Meta:
        model = LabelLogo
        fields = ('name', 'description', 'tags')

    def clean_upload(self):
        upload = self.cleaned_data.get('upload')
        if upload is None:
            if not self.instance.pk:
                raise forms.ValidationError(_('Choose an image file.'))
            return None

        limit = int(plugin_settings.get_setting('max_logo_kb')) * 1024
        if upload.size > limit:
            raise forms.ValidationError(_('The file is larger than {kb} kB.').format(kb=limit // 1024))
        extension = upload.name.rsplit('.', 1)[-1].lower() if '.' in upload.name else ''
        if extension not in LOGO_TYPES:
            raise forms.ValidationError(_('Use a PNG, JPEG, WebP or SVG file.'))

        mime, signatures = LOGO_TYPES[extension]
        content = upload.read()
        head = content[:200].lstrip()
        if not any(head.startswith(signature) for signature in signatures) and not (
            extension == 'svg' and b'<svg' in content[:2000]
        ):
            raise forms.ValidationError(_('The file is not a valid {kind} image.').format(kind=extension.upper()))
        return f'data:{mime};base64,{base64.b64encode(content).decode()}'

    def save(self, *args, **kwargs):
        if self.cleaned_data.get('upload'):
            self.instance.image = self.cleaned_data['upload']
        return super().save(*args, **kwargs)

    def _post_clean(self):
        # The model's clean() checks `image`, so set it before that runs.
        # Without a usable file the form is already invalid; the model's
        # complaint about the missing image would only repeat it.
        if 'upload' in self.errors:
            return
        if self.cleaned_data.get('upload'):
            self.instance.image = self.cleaned_data['upload']
        super()._post_clean()


class LabelLogoFilterForm(NetBoxModelFilterSetForm):
    model = LabelLogo
    fieldsets = (FieldSet('q', 'filter_id', 'tag'),)
    tag = TagFilterField(model)


class LabelLogoBulkEditForm(NetBoxModelBulkEditForm):
    model = LabelLogo
    description = forms.CharField(required=False, max_length=200, label=_('Description'))

    fieldsets = (FieldSet('description'),)
    nullable_fields = ('description',)


#
# Bulk add devices
#

# Devices added in one go at most; the same as the labels printed in one go.
MAX_DEVICES = 500


# A bracketed range in a name pattern, such as [01-24] or [a-d,x].
NAME_RANGE = re.compile(r'\[([a-zA-Z0-9]+(?:[,-][a-zA-Z0-9]+)+)\]')


def _range_values(spec):
    """
    The values of one bracketed range: "01-03,a" -> ["01", "02", "03", "a"].
    Unlike NetBox's own expansion, numbers keep their leading zeros, so
    sw-[01-24] gives sw-01 rather than sw-1.
    """
    values = []
    for part in spec.split(','):
        begin, dash, end = part.partition('-')
        if not dash:
            values.append(part)
        elif begin.isdigit() and end.isdigit() and int(begin) < int(end):
            if int(end) - int(begin) >= MAX_DEVICES:
                raise forms.ValidationError(_('Range "{range}" is longer than {max}.').format(
                    range=part, max=MAX_DEVICES,
                ))
            width = len(begin) if begin.startswith('0') else 0
            values.extend(str(number).zfill(width) for number in range(int(begin), int(end) + 1))
        elif len(begin) == len(end) == 1 and begin.isalpha() and end.isalpha() and begin < end \
                and begin.islower() == end.islower():
            values.extend(chr(code) for code in range(ord(begin), ord(end) + 1))
        else:
            raise forms.ValidationError(_('Range "{range}" is invalid.').format(range=part))
    return values


def expand_names(pattern):
    """Every name a pattern makes, in order: "sw-[1-2][a-b]" -> sw-1a, sw-1b, sw-2a, sw-2b."""
    match = NAME_RANGE.search(pattern)
    if match is None:
        return [pattern]
    head, tail = pattern[:match.start()], pattern[match.end():]
    return [head + value + rest for value in _range_values(match.group(1)) for rest in expand_names(tail)]


class NamePatternField(forms.CharField):
    """A name, or a pattern of names, cleaned to the list of names."""

    def clean(self, value):
        value = (super().clean(value) or '').strip()
        # Count first, so a pattern such as [1-400][1-400] is refused before
        # its names are made.
        count = 1
        for spec in NAME_RANGE.findall(value):
            count *= len(_range_values(spec))
        if count > MAX_DEVICES:
            raise forms.ValidationError(
                _('The pattern makes {count} devices; at most {max} can be added at once.').format(
                    count=count, max=MAX_DEVICES,
                ))
        return expand_names(value) if value else []


def _lines(value):
    """The non-blank lines of a textarea, stripped."""
    return [line.strip() for line in (value or '').splitlines() if line.strip()]


class DeviceBulkCreateForm(forms.Form):
    """
    Many devices of one type at once, named by a pattern such as
    sw-[01-24]. Everything but the name, serial and asset tag is shared.
    """
    name_pattern = NamePatternField(
        label=_('Names'), max_length=200,
        help_text=_('A range in brackets makes one device per value: <code>sw-[01-24]</code> or '
                    '<code>pdu-[a-d]</code>.'),
    )
    device_type = DynamicModelChoiceField(queryset=DeviceType.objects.all(), label=_('Device type'))
    role = DynamicModelChoiceField(queryset=DeviceRole.objects.all(), label=_('Role'))
    status = forms.ChoiceField(choices=DeviceStatusChoices, initial=DeviceStatusChoices.STATUS_ACTIVE,
                               label=_('Status'))
    platform = DynamicModelChoiceField(queryset=Platform.objects.all(), required=False, label=_('Platform'))
    site = DynamicModelChoiceField(queryset=Site.objects.all(), label=_('Site'))
    location = DynamicModelChoiceField(
        queryset=Location.objects.all(), required=False, label=_('Location'),
        query_params={'site_id': '$site'},
    )
    rack = DynamicModelChoiceField(
        queryset=Rack.objects.all(), required=False, label=_('Rack'),
        query_params={'site_id': '$site', 'location_id': '$location'},
        help_text=_('Devices are added to the rack without a position.'),
    )
    tenant = DynamicModelChoiceField(queryset=Tenant.objects.all(), required=False, label=_('Tenant'))
    description = forms.CharField(required=False, max_length=200, label=_('Description'))
    tags = DynamicModelMultipleChoiceField(queryset=Tag.objects.all(), required=False, label=_('Tags'))
    serials = forms.CharField(
        required=False, label=_('Serial numbers'), widget=forms.Textarea(attrs={'rows': 4}),
        help_text=_('Optional. One per line, in the order of the names.'),
    )
    asset_tags = forms.CharField(
        required=False, label=_('Asset tags'), widget=forms.Textarea(attrs={'rows': 4}),
        help_text=_('Optional. One per line, in the order of the names.'),
    )
    label_template = forms.ModelChoiceField(
        queryset=LabelTemplate.objects.none(), required=False, label=_('Print labels with'),
        empty_label=_('Don\'t print'),
        help_text=_('Opens the print page for the new devices.'),
    )

    fieldsets = (
        FieldSet('name_pattern', 'device_type', 'role', 'status', 'platform', name=_('Devices')),
        FieldSet('site', 'location', 'rack', name=_('Location')),
        FieldSet('tenant', 'description', 'tags', name=_('Other')),
        FieldSet('serials', 'asset_tags', name=_('Per device')),
        FieldSet('label_template', name=_('Labels')),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Only the device templates the user may see.
        templates = LabelTemplate.objects.filter(object_types=ObjectType.objects.get_for_model(Device))
        if user is not None:
            templates = templates.restrict(user, 'view')
        self.fields['label_template'].queryset = templates

    def clean(self):
        data = super().clean()
        names = data.get('name_pattern') or []
        if any(len(name) > 64 for name in names):
            self.add_error('name_pattern', _('Device names can be at most 64 characters.'))
        if len(set(names)) != len(names):
            self.add_error('name_pattern', _('The pattern makes the same name more than once.'))

        # Serials and asset tags are optional, but when given there must be
        # one per device, so none ends up on the wrong device.
        for key in ('serials', 'asset_tags'):
            values = _lines(data.get(key))
            if values and names and len(values) != len(names):
                self.add_error(key, _('{given} lines given for {count} devices.').format(
                    given=len(values), count=len(names),
                ))
            data[key] = values
        if len(set(data['asset_tags'])) != len(data['asset_tags']):
            self.add_error('asset_tags', _('Asset tags must be unique.'))
        return data


#
# Settings page
#

class SettingsForm(forms.Form):
    """One field per setting of a Settings page tab. Only these fields are
    saved, so a tab never touches the settings of another: an unchecked box
    missing from the POST would otherwise read as "off"."""

    def __init__(self, *args, keys=None, **kwargs):
        super().__init__(*args, **kwargs)
        # In the tab's order, so related settings sit together.
        self.settings = (
            list(plugin_settings.SETTINGS) if keys is None else [plugin_settings.BY_KEY[key] for key in keys]
        )
        for setting in self.settings:
            if setting.kind == plugin_settings.KIND_BOOL:
                field = forms.BooleanField(required=False)
            elif setting.kind == plugin_settings.KIND_CHOICE:
                field = forms.ChoiceField(choices=setting.choices)
            elif setting.kind == plugin_settings.KIND_MODELS:
                field = forms.CharField(required=False, validators=[_valid_models])
            else:
                field = forms.CharField(required=False)
            field.label, field.help_text = setting.label, setting.help_text
            self.fields[setting.key] = field
            if not self.is_bound:
                self.initial[setting.key] = setting.normalize(plugin_settings.get_setting(setting.key))

    def stored_values(self):
        return {
            setting.key: setting.normalize(self.cleaned_data.get(setting.key))
            for setting in self.settings
        }


def _valid_models(value):
    """Every entry names an installed model, as app_label.model."""
    from django.apps import apps

    unknown = []
    for label in plugin_settings.model_labels(value):
        try:
            apps.get_model(label)
        except (LookupError, ValueError):
            unknown.append(label)
    if unknown:
        raise forms.ValidationError(
            _('Unknown object type: %(labels)s. Use app_label.model, such as dcim.device.'),
            params={'labels': ', '.join(unknown)},
        )
