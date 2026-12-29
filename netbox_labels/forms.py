from copy import deepcopy

from django import forms
from django.db.models import Q
from django.http import QueryDict
from django.urls import reverse
from django.utils.html import format_html
from django.utils.text import capfirst
from django.utils.translation import gettext_lazy as _

from core.models import ObjectType
from extras.models import Tag
from netbox.forms import NetBoxModelBulkEditForm, NetBoxModelFilterSetForm, NetBoxModelForm, NetBoxModelImportForm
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
from utilities.forms.widgets import HTMXSelect
from utilities.views import get_view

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

# Offered even without a label template, so that people see what is missing.
COMMON_TYPES = ('dcim.cable', 'dcim.device', 'dcim.rack')

# The filters Bulk Print shows, if NetBox's own list of the object type has
# them. A few, to keep the page short: the lists offer every filter.
LOCATION_FILTERS = ('site_id', 'location_id', 'rack_id', 'device_id')
ATTRIBUTE_FILTERS = (
    'provider_id', 'group_id', 'role_id', 'device_type_id', 'type_id', 'type', 'status', 'tenant_id', 'tag',
)
# These mean the same for every object type, so they are kept when the type
# changes. A device role, for example, is not a rack role.
SHARED_FILTERS = (*LOCATION_FILTERS, 'tenant_id', 'tag')


def list_view(object_type):
    """NetBox's list page of an object type, or None if it has none that can be filtered."""
    model = object_type.model_class()
    view = get_view(model, 'list') if model else None
    if getattr(view, 'filterset', None) and getattr(view, 'filterset_form', None):
        return view
    return None


def bulk_print_types(user):
    """The object types `user` can select in Bulk Print, by name."""
    templates = LabelTemplate.objects.restrict(user, 'view')
    types = [
        object_type for object_type in public_object_types()
        .filter(Q(pk__in=templates.values('object_types')) | Q(app_label='dcim', model__in=[
            label.split('.')[1] for label in COMMON_TYPES
        ]))
        if list_view(object_type) and user.has_perm(f'{object_type.app_label}.view_{object_type.model}')
    ]
    return sorted(types, key=lambda object_type: str(object_type.model_class()._meta.verbose_name).lower())


class BulkPrintForm(forms.Form):
    """
    Selects objects of one type by a few filters, such as every switch at
    one site. The filters are the fields of NetBox's own list of that type,
    so the form's data goes straight into NetBox's filter set.
    """
    object_type = forms.ChoiceField(label=_('Object type'), widget=HTMXSelect())
    template = forms.ModelChoiceField(
        queryset=LabelTemplate.objects.none(), required=False, label=_('Label template'),
        empty_label=_('First template in the list'), help_text=_('You can also change the template on the print page.'),
    )

    def __init__(self, *args, user, object_type, object_types=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.model = object_type.model_class()
        self.list_view = list_view(object_type)
        self.fields['object_type'].choices = [
            (f'{item.app_label}.{item.model}', capfirst(item.model_class()._meta.verbose_name))
            for item in object_types or [object_type]
        ]
        self.initial['object_type'] = f'{object_type.app_label}.{object_type.model}'

        # Only the templates the user may see.
        templates = LabelTemplate.objects.restrict(user, 'view').filter(object_types=object_type)
        self.fields['template'].queryset = templates
        self.has_templates = templates.exists()
        if not self.has_templates:
            # Nothing to filter for: say what is missing instead.
            del self.fields['template']
            self.fields['object_type'].help_text = self._missing_template_text(user, object_type)
            self.fieldsets = (FieldSet('object_type'),)
            return

        self._add_filters()
        self.fieldsets = [
            FieldSet('object_type'),
            *(
                FieldSet(*names, name=title) for title, names in (
                    (_('Location'), self._present(LOCATION_FILTERS)),
                    (_('Attributes'), self._present(ATTRIBUTE_FILTERS)),
                ) if names
            ),
            FieldSet('template', name=_('Label')),
        ]

    def _present(self, names):
        return [name for name in names if name in self.fields]

    def _add_filters(self):
        fields = self.list_view.filterset_form.base_fields
        for name in (*LOCATION_FILTERS, *ATTRIBUTE_FILTERS):
            if name == 'tag' and name in fields:
                # NetBox's own tag filter also counts objects the user may not see.
                self.fields[name] = DynamicModelMultipleChoiceField(
                    queryset=Tag.objects.all(), to_field_name='slug', required=False, label=_('Tags'),
                )
            elif name in fields:
                self.fields[name] = deepcopy(fields[name])

    def missing_template_message(self):
        return _('There is no label template for {objects} yet.').format(objects=self.model._meta.verbose_name_plural)

    def _missing_template_text(self, user, object_type):
        """What to do without a template, with a link for users who may add one."""
        if not user.has_perm('netbox_labels.add_labeltemplate'):
            return self.missing_template_message()
        address = f"{reverse('plugins:netbox_labels:labeltemplate_add')}?object_types={object_type.pk}"
        return format_html(
            '{} <a href="{}">{}</a>', self.missing_template_message(), address, _('Add a label template'),
        )

    def clean(self):
        if not self.has_templates:
            raise forms.ValidationError(self.missing_template_message())
        return super().clean()

    def filters(self):
        """The filled in filters alone, as they go in a web address."""
        filters = QueryDict(mutable=True)
        for name in self._present((*LOCATION_FILTERS, *ATTRIBUTE_FILTERS)):
            values = [value for value in self.data.getlist(name) if value]
            if values:
                filters.setlist(name, values)
        return filters

    def matching(self, queryset):
        """The objects of `queryset` that match. For a valid form only."""
        matching = self.list_view.filterset(self.filters(), queryset).qs
        # A filter can find an object twice, such as through two of its tags.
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
