import base64

from django import forms
from django.utils.translation import gettext_lazy as _

from core.models import ObjectType
from netbox.forms import NetBoxModelBulkEditForm, NetBoxModelFilterSetForm, NetBoxModelForm, NetBoxModelImportForm
from utilities.forms.fields import (
    CommentField,
    ContentTypeMultipleChoiceField,
    CSVModelChoiceField,
    CSVMultipleContentTypeField,
    DynamicModelChoiceField,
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
