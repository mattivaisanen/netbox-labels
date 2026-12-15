from netbox.search import SearchIndex

from .models import LabelLogo, LabelTemplate


class LabelTemplateIndex(SearchIndex):
    model = LabelTemplate
    fields = (
        ('name', 100),
        ('description', 500),
        ('comments', 5000),
    )


class LabelLogoIndex(SearchIndex):
    model = LabelLogo
    fields = (
        ('name', 100),
        ('description', 500),
    )


indexes = [LabelTemplateIndex, LabelLogoIndex]
