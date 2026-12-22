from django import forms
from django.http import QueryDict
from django.utils.translation import gettext_lazy as _

from core.models import ObjectType
from dcim.choices import DeviceStatusChoices
from dcim.filtersets import DeviceFilterSet
from dcim.models import Device, DeviceRole, DeviceType, Location, Rack, Site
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

from . import logos, plugin_settings
from .models import LabelLogo, LabelTemplate


def public_object_types():
    return ObjectType.objects.public().order_by('app_label', 'model')


#
# Label templates
#

class LabelTemplateForm(NetBoxModelForm):
    object_types = ContentTypeMultipleChoiceField(
        queryset=public_object_types(), required=False, label=_('Object types'),
        help_text=_('This template can print labels for objects of these types.'),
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
        help_text=_('One or more object types separated by commas, for example dcim.device,dcim.rack.'),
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
        help_text=_('PNG, JPEG, WebP or SVG. SVG files and black and white images have the best print quality.'),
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
                raise forms.ValidationError(_('Select an image file.'))
            return None

        # Before reading it: a file far too large never gets into memory.
        logos.check_size(upload.size)
        extension = upload.name.rsplit('.', 1)[-1].lower() if '.' in upload.name else ''
        mime = logos.EXTENSIONS.get(extension)
        content = upload.read()
        logos.check(mime, content)
        return logos.to_data_uri(mime, content)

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
# Bulk print
#

class BulkPrintForm(forms.Form):
    """
    Picks devices by where they are and what they are, such as every
    switch at one site. The field names are the device list's filter
    names, so the form's data goes straight into NetBox's DeviceFilterSet.
    """
    site_id = DynamicModelMultipleChoiceField(queryset=Site.objects.all(), required=False, label=_('Site'))
    location_id = DynamicModelMultipleChoiceField(
        queryset=Location.objects.all(), required=False, label=_('Location'),
        query_params={'site_id': '$site_id'},
    )
    rack_id = DynamicModelMultipleChoiceField(
        queryset=Rack.objects.all(), required=False, label=_('Rack'),
        query_params={'site_id': '$site_id', 'location_id': '$location_id'},
    )
    role_id = DynamicModelMultipleChoiceField(queryset=DeviceRole.objects.all(), required=False, label=_('Role'))
    device_type_id = DynamicModelMultipleChoiceField(
        queryset=DeviceType.objects.all(), required=False, label=_('Device type'),
    )
    status = forms.MultipleChoiceField(choices=DeviceStatusChoices, required=False, label=_('Status'))
    tenant_id = DynamicModelMultipleChoiceField(queryset=Tenant.objects.all(), required=False, label=_('Tenant'))
    tag = DynamicModelMultipleChoiceField(
        queryset=Tag.objects.all(), to_field_name='slug', required=False, label=_('Tags'),
    )
    template = forms.ModelChoiceField(
        queryset=LabelTemplate.objects.none(), required=False, label=_('Label template'),
        empty_label=_('First template in the list'), help_text=_('You can also change the template on the print page.'),
    )

    fieldsets = (
        FieldSet('site_id', 'location_id', 'rack_id', name=_('Location')),
        FieldSet('role_id', 'device_type_id', 'status', 'tenant_id', 'tag', name=_('Device')),
        FieldSet('template', name=_('Label')),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Only the device templates the user may see.
        templates = LabelTemplate.objects.filter(object_types=ObjectType.objects.get_for_model(Device))
        if user is not None:
            templates = templates.restrict(user, 'view')
        self.fields['template'].queryset = templates

    def device_filters(self):
        """The filled in filters alone, as they go in a web address."""
        filters = QueryDict(mutable=True)
        for name in self.fields:
            values = [value for value in self.data.getlist(name) if value]
            if values and name != 'template':
                filters.setlist(name, values)
        return filters

    def devices(self, queryset):
        """The devices of `queryset` that match. For a valid form only."""
        matching = DeviceFilterSet(self.device_filters(), queryset).qs
        # A filter can find a device twice, such as through two of its tags.
        return queryset.filter(pk__in=matching.order_by().values('pk'))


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
            _('Unknown object types: %(labels)s. Use the format app_label.model, for example dcim.device.'),
            params={'labels': ', '.join(unknown)},
        )
