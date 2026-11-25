from django.contrib import admin
from django.urls import include, path

from apps.api.documentation import schema, swagger

urlpatterns = [
    path("api/schema/", schema, name="api-schema"),
    path("api/docs/", swagger, name="api-docs"),
    path("api/v1/", include("apps.api.urls")),
    path("admin/", admin.site.urls),
    path("", include("apps.core.urls")),
    path("importacoes/", include("apps.etl.urls")),
]
