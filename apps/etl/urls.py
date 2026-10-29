from django.urls import path

from . import views

app_name = "etl"
urlpatterns = [
    path("", views.upload, name="upload"),
    path("<uuid:pk>/", views.detail, name="detail"),
    path("<uuid:pk>/confirmar/", views.confirm, name="confirm"),
    path("<uuid:pk>/original/", views.download, name="download"),
]
