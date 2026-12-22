"""
The Print Label button on object pages, and Print Labels above object
lists, for every object type some label template is for.
"""
from django.contrib.contenttypes.models import ContentType

from netbox.plugins import PluginTemplateExtension

from .models import LabelTemplate
from .placeholders import setting
from .plugin_settings import model_labels
from .views import print_url


def templates_for(model, user):
    """The label templates `user` may see for objects of `model`."""
    if model is None or model._meta.app_label == 'netbox_labels':
        return []
    allowed = model_labels(setting('button_models'))
    if allowed and model._meta.label_lower not in allowed:
        return []
    if not user.has_perm('netbox_labels.view_labeltemplate'):
        return []
    object_type = ContentType.objects.get_for_model(model)
    return list(LabelTemplate.objects.restrict(user, 'view').filter(object_types=object_type).only('pk', 'name'))


class PrintLabelButton(PluginTemplateExtension):
    # Every model; templates_for() decides where the button shows.
    models = None

    def buttons(self):
        obj = self.context.get('object')
        request = self.context.get('request')
        if obj is None or request is None or not getattr(obj, 'pk', None):
            return ''
        templates = templates_for(type(obj), request.user)
        if not templates:
            return ''
        object_type = ContentType.objects.get_for_model(obj)
        return self.render('netbox_labels/inc/print_button.html', extra_context={
            'choices': [(template, print_url(object_type, [obj.pk], template)) for template in templates],
        })

    def list_buttons(self):
        # NetBox documents "model", but passes the list's model as "object".
        model = self.context.get('model') or self.context.get('object')
        request = self.context.get('request')
        if model is None or request is None:
            return ''
        templates = templates_for(model, request.user)
        if not templates:
            return ''
        object_type = ContentType.objects.get_for_model(model)
        return self.render('netbox_labels/inc/list_button.html', extra_context={
            'choices': [(template, print_url(object_type, [], template)) for template in templates],
        })


template_extensions = [PrintLabelButton]
