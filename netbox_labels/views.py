from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.generic import View

from core.models import ObjectType
from netbox.object_actions import AddObject, BulkDelete, BulkEdit, BulkExport
from netbox.views import generic
from utilities.forms import restrict_form_fields
from utilities.htmx import htmx_partial
from utilities.query import count_related
from utilities.views import ConditionalLoginRequiredMixin, register_model_view

from . import editor_text, filtersets, forms, layout, logos, placeholders, plugin_settings, tables
from .models import LabelLogo, LabelTemplate, PluginSetting

# Labels printed in one go at most; more would make a print page the
# browser struggles to lay out.
MAX_LABELS = 500


def object_type_from(value):
    """The ObjectType for "dcim.device", or Http404."""
    app_label, _dot, model = (value or '').lower().partition('.')
    object_type = ObjectType.objects.filter(app_label=app_label, model=model).first()
    model_class = object_type.model_class() if object_type else None
    # Labels are for NetBox objects: those with a page and object permissions.
    if model_class is None or not hasattr(model_class, 'get_absolute_url') \
            or not hasattr(model_class._default_manager, 'restrict'):
        raise Http404(_('Unknown object type.'))
    return object_type


def viewable(request, model):
    """The objects of `model` the user may view."""
    if not request.user.has_perm(f'{model._meta.app_label}.view_{model._meta.model_name}'):
        raise PermissionDenied
    return model._default_manager.restrict(request.user, 'view')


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
        return {
            'editor_config': {
                'initial': template_json(instance),
                'initialLogo': str(instance.logo_id or ''),
                'objectTypeLabels': {
                    str(object_type.pk): f'{object_type.app_label}.{object_type.model}'
                    for object_type in forms.public_object_types()
                },
                'qrLevel': placeholders.setting('qr_error_correction'),
                'urls': {
                    'preview': reverse('plugins:netbox_labels:preview_data'),
                    'objects': reverse('plugins:netbox_labels:object_search'),
                    # The editor puts the ID of the picked logo in place of 0.
                    'logo': reverse('plugins:netbox_labels:logo_image', args=[0]),
                },
                'strings': editor_text.strings(),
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
    queryset = LabelLogo.objects.annotate(template_count=count_related(LabelTemplate, 'logo')).prefetch_related('tags')
    filterset = filtersets.LabelLogoFilterSet
    filterset_form = forms.LabelLogoFilterForm
    table = tables.LabelLogoTable
    # Only the actions that have a page here.
    actions = (AddObject, BulkExport, BulkEdit, BulkDelete)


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
    queryset = LabelLogo.objects.annotate(template_count=count_related(LabelTemplate, 'logo'))
    filterset = filtersets.LabelLogoFilterSet
    table = tables.LabelLogoTable
    form = forms.LabelLogoBulkEditForm


@register_model_view(LabelLogo, 'bulk_delete', path='delete', detail=False)
class LabelLogoBulkDeleteView(generic.BulkDeleteView):
    queryset = LabelLogo.objects.annotate(template_count=count_related(LabelTemplate, 'logo'))
    filterset = filtersets.LabelLogoFilterSet
    table = tables.LabelLogoTable


class LogoImageView(ConditionalLoginRequiredMixin, View):
    """The image of a logo by itself, for the logo list and the editor."""

    def get(self, request, pk):
        logo = get_object_or_404(LabelLogo.objects.restrict(request.user, 'view'), pk=pk)
        mime, content = logos.parse(logo.image)
        if mime not in logos.TYPES:
            raise Http404
        return HttpResponse(content, content_type=mime, headers={
            'Cache-Control': 'private, max-age=86400',
            # An SVG file opened on its own is a document: keep it to drawing.
            'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox",
            'X-Content-Type-Options': 'nosniff',
        })


#
# Printing
#

class PrintView(ConditionalLoginRequiredMixin, View):
    """
    The print page: one label per printed page, sized to the template.
    Made for label printers; the browser's print dialog sends it.

    The objects are given by ID (?object_type=dcim.device&pk=1&pk=2 or
    pk=1,2) or by Bulk Print's filters (&filter=1&site_id=3).
    Also takes a POST with the same fields: a long list of IDs does not fit
    in a web address.
    """

    def get(self, request):
        return self._page(request, request.GET)

    def post(self, request):
        return self._page(request, request.POST)

    @staticmethod
    def _picked(request, object_type, params):
        """
        The objects asked for, as (queryset, IDs in the order picked, the
        parameters that pick them again). There is no order with filters.
        """
        objects = viewable(request, object_type.model_class())
        if 'filter' in params and forms.list_view(object_type):
            form = forms.BulkPrintForm(params, user=request.user, object_type=object_type)
            restrict_form_fields(form, request.user)
            filters = form.filters()
            objects = form.matching(objects) if form.is_valid() else objects.none()
            return objects, [], [('filter', '1'), *((name, v) for name, values in filters.lists() for v in values)]
        # Repeated IDs would only count twice towards the limit.
        pks = list(dict.fromkeys(
            int(pk) for value in params.getlist('pk') for pk in value.split(',') if pk.isdecimal()
        ))
        return objects.filter(pk__in=pks), pks, [('pk', ','.join(map(str, pks)))]

    def _page(self, request, params):
        object_type = object_type_from(params.get('object_type'))
        model = object_type.model_class()

        templates = LabelTemplate.objects.restrict(request.user, 'view').filter(object_types=object_type)
        template = None
        if params.get('template', '').isdecimal():
            template = templates.filter(pk=params['template']).select_related('logo').first()
        template = template or templates.select_related('logo').first()

        queryset, pks, selection = self._picked(request, object_type, params)
        if pks:
            queryset = queryset.filter(pk__in=pks[:MAX_LABELS])
        texts = layout.texts(template.layout) if template else []
        # One more than fits, to know whether any were left out.
        objects = placeholders.load(queryset[:MAX_LABELS + 1], texts, request)
        left_out = len(pks) > MAX_LABELS or len(objects) > MAX_LABELS
        objects = objects[:MAX_LABELS]
        if pks:
            # Keep the order the objects were picked in.
            order = {pk: index for index, pk in enumerate(pks)}
            objects.sort(key=lambda obj: order[obj.pk])

        try:
            copies = min(max(int(params.get('copies', 1)), 1), 50)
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
            'selection': selection,
            'left_out': left_out,
            'max_labels': MAX_LABELS,
            'copies': copies,
            'return_url': objects[0].get_absolute_url() if len(objects) == 1 else '',
        })


class BulkPrintView(ConditionalLoginRequiredMixin, View):
    """
    Labels -> Bulk Print: select an object type and a few filters, such as
    every rack at one site, and open the print page for all that match.
    """
    template_name = 'netbox_labels/bulk_print.html'

    @staticmethod
    def _object_type(object_types, label):
        """The type called `label`, else devices, else the first one."""
        by_label = {f'{item.app_label}.{item.model}': item for item in object_types}
        return by_label.get(label) or by_label.get('dcim.device') or object_types[0]

    def get(self, request):
        object_types = forms.bulk_print_types(request.user)
        if not object_types:
            raise PermissionDenied
        # Addresses from before there was a choice of type have none: devices.
        params = request.GET.copy()
        params.setdefault('object_type', 'dcim.device')
        object_type = self._object_type(object_types, params['object_type'])
        # The form submits with GET, so a filled-in page can be bookmarked.
        form = forms.BulkPrintForm(
            params if 'show' in params else None, user=request.user,
            object_type=object_type, object_types=object_types,
            # After a change of type, keep the filters that fit every type.
            initial={name: params.getlist(name) for name in forms.SHARED_FILTERS if name in params},
        )
        restrict_form_fields(form, request.user)
        if htmx_partial(request):
            # Another type was selected: only the fields change.
            return render(request, 'htmx/form.html', {'form': form})
        if form.is_valid():
            count = form.matching(viewable(request, form.model)).count()
            names = form.model._meta.verbose_name_plural
            if not count:
                form.add_error(None, _('No {objects} match the filters.').format(objects=names))
            elif count > MAX_LABELS:
                form.add_error(None, _('More than {max} {objects} match. Add more filters.').format(
                    max=MAX_LABELS, objects=names,
                ))
            else:
                # The filters rather than the objects, so the address stays short.
                url = print_url(object_type, template=form.cleaned_data.get('template'))
                return redirect(f'{url}&filter=1&{form.filters().urlencode()}')
        return render(request, self.template_name, {'form': form})


class PreviewDataView(ConditionalLoginRequiredMixin, View):
    """
    JSON for the editor's live preview: the texts filled in for one object
    (?object_type=dcim.device&pk=7&text=...&text=...), or for the first
    object of the type when no pk is given, plus the placeholders the type
    offers. Only for users who may add or change templates, as the editor is.
    """

    def get(self, request):
        if not (request.user.has_perm('netbox_labels.add_labeltemplate')
                or request.user.has_perm('netbox_labels.change_labeltemplate')):
            raise PermissionDenied
        object_type = object_type_from(request.GET.get('object_type'))
        model = object_type.model_class()
        objects = viewable(request, model)
        pk = request.GET.get('pk', '')
        obj = objects.filter(pk=pk).first() if pk.isdecimal() else objects.order_by('pk').first()
        texts = request.GET.getlist('text')[:layout.MAX_ELEMENTS]
        data = {
            'suggestions': placeholders.suggestions(model),
            'blocked': placeholders.blocked(texts),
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
            condition = Q(pk=query) if query.isdecimal() else Q()
            for name in names:
                condition |= Q(**{f'{name}__icontains': query})
            if not names and not query.isdecimal():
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
# Settings
#

class SettingsView(ConditionalLoginRequiredMixin, View):
    """Labels -> Settings, superusers only. See plugin_settings.py."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse('login')}?next={request.path}")
        if not request.user.is_superuser:
            raise PermissionDenied(_('Only superusers can change the Labels settings.'))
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
            plugin_settings.reset(reset_key, user=request.user)
            messages.success(request, _('{setting} now uses the value from configuration.py.').format(
                setting=plugin_settings.BY_KEY[reset_key].label,
            ))
            return redirect(self._tab_url(tab))
        form = forms.SettingsForm(request.POST, keys=tab.keys)
        if not form.is_valid():
            return self._render(request, tab, form)
        for key, value in form.stored_values().items():
            plugin_settings.save(key, value, user=request.user)
        messages.success(request, _('The {tab} settings were saved.').format(tab=tab.label))
        return redirect(self._tab_url(tab))
