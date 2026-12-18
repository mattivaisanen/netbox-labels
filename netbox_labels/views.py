from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.generic import View

from core.models import ObjectType
from dcim.models import Device
from extras.models import CustomField
from netbox.views import generic
from utilities.views import ConditionalLoginRequiredMixin, register_model_view

from . import filtersets, forms, layout, placeholders, plugin_settings, tables
from .models import LabelLogo, LabelTemplate, PluginSetting

# Labels printed in one go at most; more would make a print page the
# browser struggles to lay out.
MAX_LABELS = 500


def object_type_from(value):
    """The ObjectType for "dcim.device", or Http404."""
    app_label, _dot, model = (value or '').lower().partition('.')
    object_type = ObjectType.objects.filter(app_label=app_label, model=model).first()
    if object_type is None or object_type.model_class() is None:
        raise Http404(_('Unknown object type.'))
    return object_type


def viewable(request, model):
    """The objects of `model` the user may view."""
    if not request.user.has_perm(f'{model._meta.app_label}.view_{model._meta.model_name}'):
        raise PermissionDenied
    queryset = model.objects.all()
    return queryset.restrict(request.user, 'view') if hasattr(queryset, 'restrict') else queryset


def label_data(template, obj, request):
    """What the renderer needs for one label: the filled in texts and the QR text."""
    return {
        'id': obj.pk,
        'display': str(obj),
        'texts': placeholders.resolve_many(layout.texts(template.layout), obj, request),
        'qr': placeholders.qr_text(obj, request),
    }


def template_json(template):
    """A template as the renderer and editor take it."""
    return {
        'id': template.pk,
        'name': template.name,
        'width': float(template.width),
        'height': float(template.height),
        'layout': template.layout,
        'logo': template.logo.image if template.logo else None,
        'qrLevel': placeholders.setting('qr_error_correction'),
    }


#
# Label templates
#

@register_model_view(LabelTemplate, 'list', path='', detail=False)
class LabelTemplateListView(generic.ObjectListView):
    queryset = LabelTemplate.objects.select_related('logo').prefetch_related('object_types', 'tags')
    filterset = filtersets.LabelTemplateFilterSet
    filterset_form = forms.LabelTemplateFilterForm
    table = tables.LabelTemplateTable


@register_model_view(LabelTemplate)
class LabelTemplateView(generic.ObjectView):
    queryset = LabelTemplate.objects.select_related('logo').prefetch_related('object_types')

    def get_extra_context(self, request, instance):
        # A preview with the first object of the template's first type the
        # user may see, so the page shows a real label.
        sample, sample_type = None, None
        for object_type in instance.object_types.all():
            model = object_type.model_class()
            if model is None or not request.user.has_perm(f'{model._meta.app_label}.view_{model._meta.model_name}'):
                continue
            sample = viewable(request, model).order_by('pk').first()
            if sample is not None:
                sample_type = object_type
                break
        return {
            'label_template': template_json(instance),
            'sample': label_data(instance, sample, request) if sample else None,
            'sample_object': sample,
            'sample_type': f'{sample_type.app_label}.{sample_type.model}' if sample_type else '',
        }


@register_model_view(LabelTemplate, 'add', detail=False)
@register_model_view(LabelTemplate, 'edit')
class LabelTemplateEditView(generic.ObjectEditView):
    queryset = LabelTemplate.objects.all()
    form = forms.LabelTemplateForm
    template_name = 'netbox_labels/labeltemplate_edit.html'

    def get_extra_context(self, request, instance):
        # Everything the editor needs, handed over as JSON (see editor.js).
        logos = {str(logo.pk): logo.image for logo in LabelLogo.objects.restrict(request.user, 'view')}
        return {
            'editor_config': {
                'initial': template_json(instance),
                'logos': logos,
                'objectTypeLabels': {
                    str(object_type.pk): f'{object_type.app_label}.{object_type.model}'
                    for object_type in forms.public_object_types()
                },
                'qrLevel': placeholders.setting('qr_error_correction'),
                'urls': {
                    'preview': reverse('plugins:netbox_labels:preview_data'),
                    'objects': reverse('plugins:netbox_labels:object_search'),
                },
            },
        }


@register_model_view(LabelTemplate, 'delete')
class LabelTemplateDeleteView(generic.ObjectDeleteView):
    queryset = LabelTemplate.objects.all()


@register_model_view(LabelTemplate, 'bulk_import', path='import', detail=False)
class LabelTemplateBulkImportView(generic.BulkImportView):
    queryset = LabelTemplate.objects.all()
    model_form = forms.LabelTemplateImportForm


@register_model_view(LabelTemplate, 'bulk_edit', path='edit', detail=False)
class LabelTemplateBulkEditView(generic.BulkEditView):
    queryset = LabelTemplate.objects.all()
    filterset = filtersets.LabelTemplateFilterSet
    table = tables.LabelTemplateTable
    form = forms.LabelTemplateBulkEditForm


@register_model_view(LabelTemplate, 'bulk_delete', path='delete', detail=False)
class LabelTemplateBulkDeleteView(generic.BulkDeleteView):
    queryset = LabelTemplate.objects.all()
    filterset = filtersets.LabelTemplateFilterSet
    table = tables.LabelTemplateTable


#
# Logos
#

@register_model_view(LabelLogo, 'list', path='', detail=False)
class LabelLogoListView(generic.ObjectListView):
    queryset = LabelLogo.objects.prefetch_related('tags')
    filterset = filtersets.LabelLogoFilterSet
    filterset_form = forms.LabelLogoFilterForm
    table = tables.LabelLogoTable


@register_model_view(LabelLogo)
class LabelLogoView(generic.ObjectView):
    queryset = LabelLogo.objects.all()


@register_model_view(LabelLogo, 'add', detail=False)
@register_model_view(LabelLogo, 'edit')
class LabelLogoEditView(generic.ObjectEditView):
    queryset = LabelLogo.objects.all()
    form = forms.LabelLogoForm


@register_model_view(LabelLogo, 'delete')
class LabelLogoDeleteView(generic.ObjectDeleteView):
    queryset = LabelLogo.objects.all()


@register_model_view(LabelLogo, 'bulk_edit', path='edit', detail=False)
class LabelLogoBulkEditView(generic.BulkEditView):
    queryset = LabelLogo.objects.all()
    filterset = filtersets.LabelLogoFilterSet
    table = tables.LabelLogoTable
    form = forms.LabelLogoBulkEditForm


@register_model_view(LabelLogo, 'bulk_delete', path='delete', detail=False)
class LabelLogoBulkDeleteView(generic.BulkDeleteView):
    queryset = LabelLogo.objects.all()
    filterset = filtersets.LabelLogoFilterSet
    table = tables.LabelLogoTable


#
# Printing
#

class PrintView(ConditionalLoginRequiredMixin, View):
    """
    The print page: one label per printed page, sized to the template, for
    each object picked (?object_type=dcim.device&pk=1&pk=2&template=3).
    Made for label printers; the browser's print dialog sends it.
    """

    def get(self, request):
        object_type = object_type_from(request.GET.get('object_type'))
        model = object_type.model_class()

        templates = LabelTemplate.objects.restrict(request.user, 'view').filter(object_types=object_type)
        template = None
        if request.GET.get('template', '').isdigit():
            template = templates.filter(pk=request.GET['template']).select_related('logo').first()
        template = template or templates.select_related('logo').first()

        pks = [pk for pk in request.GET.getlist('pk') if pk.isdigit()][:MAX_LABELS]
        objects = list(viewable(request, model).filter(pk__in=pks)) if pks else []
        # Keep the order the objects were picked in.
        order = {int(pk): index for index, pk in enumerate(pks)}
        objects.sort(key=lambda obj: order.get(obj.pk, 0))

        try:
            copies = min(max(int(request.GET.get('copies', 1)), 1), 50)
        except ValueError:
            copies = 1

        return render(request, 'netbox_labels/print.html', {
            'object_type': object_type,
            'object_type_label': f'{object_type.app_label}.{object_type.model}',
            'model_name': model._meta.verbose_name_plural if len(objects) != 1 else model._meta.verbose_name,
            'templates': templates,
            'template': template,
            'template_data': template_json(template) if template else None,
            'labels': [label_data(template, obj, request) for obj in objects] if template else [],
            'objects': objects,
            'pks': pks,
            'copies': copies,
            'return_url': objects[0].get_absolute_url() if len(objects) == 1 else '',
        })


class PreviewDataView(ConditionalLoginRequiredMixin, View):
    """
    JSON for the editor's live preview: the texts filled in for one object
    (?object_type=dcim.device&pk=7&text=...&text=...), or for the first
    object of the type when no pk is given, plus the placeholders the type
    offers.
    """

    def get(self, request):
        if not (request.user.has_perm('netbox_labels.add_labeltemplate')
                or request.user.has_perm('netbox_labels.change_labeltemplate')
                or request.user.has_perm('netbox_labels.view_labeltemplate')):
            raise PermissionDenied
        object_type = object_type_from(request.GET.get('object_type'))
        model = object_type.model_class()
        objects = viewable(request, model)
        pk = request.GET.get('pk', '')
        obj = objects.filter(pk=pk).first() if pk.isdigit() else objects.order_by('pk').first()
        texts = request.GET.getlist('text')[:layout.MAX_ELEMENTS]
        data = {
            'suggestions': placeholders.suggestions(model),
            'object': None,
        }
        if obj is not None:
            data['object'] = {
                'id': obj.pk,
                'display': str(obj),
                'texts': placeholders.resolve_many(texts, obj, request),
                'qr': placeholders.qr_text(obj, request),
            }
        return JsonResponse(data)


class ObjectSearchView(ConditionalLoginRequiredMixin, View):
    """JSON list of objects of a type matching ?q=, for the editor's preview picker."""

    def get(self, request):
        object_type = object_type_from(request.GET.get('object_type'))
        model = object_type.model_class()
        objects = viewable(request, model)
        query = request.GET.get('q', '').strip()
        if query:
            names = [name for name in ('name', 'label', 'cid', 'address', 'prefix', 'serial', 'asset_tag')
                     if any(field.name == name for field in model._meta.get_fields())]
            condition = Q(pk=query) if query.isdigit() else Q()
            for name in names:
                condition |= Q(**{f'{name}__icontains': query})
            if not names and not query.isdigit():
                return JsonResponse({'results': []})
            objects = objects.filter(condition)
        results = [{'id': obj.pk, 'display': str(obj)} for obj in objects.order_by('pk')[:20]]
        return JsonResponse({'results': results})


def print_url(object_type, pks=(), template=None):
    """Address of the print page for some objects."""
    url = reverse('plugins:netbox_labels:print') + f'?object_type={object_type.app_label}.{object_type.model}'
    url += ''.join(f'&pk={pk}' for pk in pks)
    if template is not None:
        url += f'&template={template.pk}'
    return url


#
# Bulk add devices
#

class DeviceBulkCreateView(ConditionalLoginRequiredMixin, View):
    """
    Labels -> Bulk Add Devices: many devices from a name pattern in one go,
    then straight to the print page for their labels. Needs the same
    permission as adding a device in NetBox.
    """
    template_name = 'netbox_labels/device_bulk_add.html'

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse('login')}?next={request.path}")
        if not request.user.has_perm('dcim.add_device'):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        return render(request, self.template_name, {'form': forms.DeviceBulkCreateForm(user=request.user)})

    def post(self, request):
        form = forms.DeviceBulkCreateForm(request.POST, user=request.user)
        if form.is_valid():
            try:
                # All or nothing: one bad device rolls back the others.
                with transaction.atomic():
                    devices = self.create_devices(request, form.cleaned_data)
            except ValidationError as error:
                for message in error.messages:
                    form.add_error(None, message)
            else:
                messages.success(request, _('Added {count} devices.').format(count=len(devices)))
                template = form.cleaned_data.get('label_template')
                pks = [device.pk for device in devices]
                if template is not None:
                    return redirect(print_url(ObjectType.objects.get_for_model(Device), pks, template))
                return redirect(reverse('dcim:device_list') + '?' + '&'.join(f'id={pk}' for pk in pks))
        return render(request, self.template_name, {'form': form})

    @staticmethod
    def create_devices(request, data):
        """Save one device per name. Raises ValidationError naming the device that failed."""
        # Custom fields start at their defaults, as on NetBox's own add form.
        custom_fields = {
            field.name: field.default
            for field in CustomField.objects.get_for_model(Device) if field.default is not None
        }
        shared = {key: data[key] for key in (
            'device_type', 'role', 'status', 'platform', 'site', 'location', 'rack', 'tenant', 'description',
        )}
        devices = []
        for index, name in enumerate(data['name_pattern']):
            device = Device(
                name=name,
                serial=data['serials'][index] if data['serials'] else '',
                asset_tag=data['asset_tags'][index] if data['asset_tags'] else None,
                custom_field_data=dict(custom_fields),
                **shared,
            )
            try:
                device.full_clean()
            except ValidationError as error:
                raise ValidationError(_('{name}: {problem}').format(name=name, problem=' '.join(error.messages)))
            device.save()
            device.tags.set(data['tags'])
            devices.append(device)

        # Object permissions may limit which devices the user can add, for
        # example to some sites only. Check the saved devices against them.
        allowed = Device.objects.restrict(request.user, 'add').filter(pk__in=[device.pk for device in devices])
        if allowed.count() != len(devices):
            raise ValidationError(_('Your permissions do not allow adding these devices.'))
        return devices


#
# Settings
#

class SettingsView(ConditionalLoginRequiredMixin, View):
    """Labels -> Settings, superusers only. See plugin_settings.py."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse('login')}?next={request.path}")
        if not request.user.is_superuser:
            raise PermissionDenied(_('Only superusers can change Labels settings.'))
        return super().dispatch(request, *args, **kwargs)

    @staticmethod
    def _tab(request):
        """The tab in ?tab=, else the first one."""
        return plugin_settings.TAB_BY_SLUG.get(request.GET.get('tab'), plugin_settings.TABS[0])

    @staticmethod
    def _tab_url(tab):
        return f"{reverse('plugins:netbox_labels:settings')}?tab={tab.slug}"

    def _render(self, request, tab, form):
        saved = {row.key: row for row in PluginSetting.objects.select_related('updated_by')}
        rows = [
            {'field': form[setting.key], 'source': plugin_settings.source(setting.key), 'saved': saved.get(setting.key)}
            for setting in form.settings
        ]
        # Each tab shows how many of its settings are saved here, like the
        # counts on NetBox's object tabs.
        tabs = [
            {'tab': other, 'saved': sum(key in saved for key in other.keys)}
            for other in plugin_settings.TABS
        ]
        return render(request, 'netbox_labels/settings.html', {
            'form': form, 'rows': rows, 'tab': tab, 'tabs': tabs,
        })

    def get(self, request):
        tab = self._tab(request)
        return self._render(request, tab, forms.SettingsForm(keys=tab.keys))

    def post(self, request):
        tab = self._tab(request)
        reset_key = request.POST.get('reset')
        if reset_key in plugin_settings.BY_KEY:
            plugin_settings.reset(reset_key)
            messages.success(request, _('{setting} now follows configuration.py.').format(
                setting=plugin_settings.BY_KEY[reset_key].label,
            ))
            return redirect(self._tab_url(tab))
        form = forms.SettingsForm(request.POST, keys=tab.keys)
        if not form.is_valid():
            return self._render(request, tab, form)
        for key, value in form.stored_values().items():
            plugin_settings.save(key, value, user=request.user)
        messages.success(request, _('{tab} settings saved.').format(tab=tab.label))
        return redirect(self._tab_url(tab))
