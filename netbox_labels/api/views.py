from netbox.api.viewsets import NetBoxModelViewSet

from .. import filtersets
from ..models import LabelLogo, LabelTemplate
from . import serializers


class LabelTemplateViewSet(NetBoxModelViewSet):
    queryset = LabelTemplate.objects.select_related('logo').prefetch_related('object_types', 'tags')
    serializer_class = serializers.LabelTemplateSerializer
    filterset_class = filtersets.LabelTemplateFilterSet


class LabelLogoViewSet(NetBoxModelViewSet):
    queryset = LabelLogo.objects.prefetch_related('tags')
    serializer_class = serializers.LabelLogoSerializer
    filterset_class = filtersets.LabelLogoFilterSet
