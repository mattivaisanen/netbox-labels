import django_filters
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from core.models import ObjectType
from netbox.filtersets import NetBoxModelFilterSet

from .models import LabelLogo, LabelTemplate


class LabelTemplateFilterSet(NetBoxModelFilterSet):
    object_type_id = django_filters.ModelMultipleChoiceFilter(
        queryset=ObjectType.objects.all(), field_name='object_types', label=_('Object type (ID)'),
    )
    # "dcim.device": the templates for one kind of object.
    object_type = django_filters.CharFilter(method='filter_object_type', label=_('Object type (app.model)'))
    logo_id = django_filters.ModelMultipleChoiceFilter(queryset=LabelLogo.objects.all(), label=_('Logo (ID)'))

    class Meta:
        model = LabelTemplate
        fields = ('id', 'name', 'description', 'width', 'height')

    def search(self, queryset, name, value):
        if not value.strip():
            return queryset
        return queryset.filter(Q(name__icontains=value) | Q(description__icontains=value))

    def filter_object_type(self, queryset, name, value):
        app_label, _dot, model = value.lower().partition('.')
        return queryset.filter(object_types__app_label=app_label, object_types__model=model)


class LabelLogoFilterSet(NetBoxModelFilterSet):
    class Meta:
        model = LabelLogo
        fields = ('id', 'name', 'description')

    def search(self, queryset, name, value):
        if not value.strip():
            return queryset
        return queryset.filter(Q(name__icontains=value) | Q(description__icontains=value))
