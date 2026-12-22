from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from core.models import ObjectType
from netbox.api.fields import ContentTypeField
from netbox.api.serializers import NetBoxModelSerializer

from .. import layout
from ..models import LabelLogo, LabelTemplate


class LabelLogoSerializer(NetBoxModelSerializer):
    class Meta:
        model = LabelLogo
        fields = (
            'id', 'url', 'display_url', 'display', 'name', 'description', 'image', 'tags', 'custom_fields',
            'created', 'last_updated',
        )
        brief_fields = ('id', 'url', 'display', 'name', 'description')


class LabelTemplateSerializer(NetBoxModelSerializer):
    object_types = ContentTypeField(queryset=ObjectType.objects.public(), many=True, required=False)
    logo = LabelLogoSerializer(nested=True, required=False, allow_null=True)
    ratio = serializers.CharField(read_only=True)

    class Meta:
        model = LabelTemplate
        fields = (
            'id', 'url', 'display_url', 'display', 'name', 'description', 'object_types', 'width', 'height', 'ratio',
            'logo', 'layout', 'comments', 'tags', 'custom_fields', 'created', 'last_updated',
        )
        brief_fields = ('id', 'url', 'display', 'name', 'description')

    def validate(self, data):
        # Store the layout as the model's clean() leaves it (defaults filled
        # in); NetBox runs clean() only on a copy of the instance.
        data = super().validate(data)
        if self.nested:
            return data  # An existing template, not data to store.
        if 'layout' in data:
            width = data.get('width', getattr(self.instance, 'width', None))
            height = data.get('height', getattr(self.instance, 'height', None))
            try:
                data['layout'] = layout.clean(data['layout'], width, height)
            except DjangoValidationError as error:
                raise serializers.ValidationError({'layout': error.messages})
        return data
