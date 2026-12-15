from netbox.api.routers import NetBoxRouter

from . import views

router = NetBoxRouter()
router.register('templates', views.LabelTemplateViewSet)
router.register('logos', views.LabelLogoViewSet)

urlpatterns = router.urls
