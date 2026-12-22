"""
Links the starter label templates to their object types on a brand new
NetBox, where the object types do not exist yet while migrations run.
"""
from importlib import import_module


def link_missing_types(**kwargs):
    """
    After migrate: link what 0002_default_templates could not. Only templates
    created in this same run are touched, never ones people have edited.
    """
    from core.models import ObjectType

    from .models import LabelTemplate

    missing = import_module('netbox_labels.migrations.0002_default_templates').MISSING_TYPES
    for pk, labels in missing.items():
        template = LabelTemplate.objects.filter(pk=pk).first()
        if template is None:
            continue
        for label in labels:
            app_label, model = label.split('.')
            object_type = ObjectType.objects.filter(app_label=app_label, model=model).first()
            if object_type is not None:
                template.object_types.add(object_type)
    missing.clear()
