from django.urls import include, path

from utilities.urls import get_model_urls

from . import assets, views

urlpatterns = [
    path('templates/', include(get_model_urls('netbox_labels', 'labeltemplate', detail=False))),
    path('templates/<int:pk>/', include(get_model_urls('netbox_labels', 'labeltemplate'))),
    path('logos/', include(get_model_urls('netbox_labels', 'labellogo', detail=False))),
    path('logos/<int:pk>/', include(get_model_urls('netbox_labels', 'labellogo'))),

    path('print/', views.PrintView.as_view(), name='print'),
    path('devices/add/', views.DeviceBulkCreateView.as_view(), name='device_bulk_add'),
    path('settings/', views.SettingsView.as_view(), name='settings'),
    path('editor/preview/', views.PreviewDataView.as_view(), name='preview_data'),
    path('editor/objects/', views.ObjectSearchView.as_view(), name='object_search'),
    path('assets/<str:name>', assets.asset, name='asset'),
]
