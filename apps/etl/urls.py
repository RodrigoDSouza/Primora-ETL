from django.urls import path

from . import audit_views, views

app_name = "etl"
urlpatterns = [
    path("", views.upload, name="upload"),
    path("auditoria/", audit_views.audit_history, name="audit_history"),
    path("auditoria/execucoes/<uuid:pk>/", audit_views.audit_execution, name="audit_execution"),
    path("<uuid:pk>/", views.detail, name="detail"),
    path("<uuid:pk>/confirmar/", views.confirm, name="confirm"),
    path("<uuid:pk>/original/", views.download, name="download"),
    path("<uuid:pk>/tratar/", views.process, name="process"),
    path("<uuid:pk>/tratamento/", views.processing, name="processing"),
]
