from django.conf import settings
from django.http import HttpResponseForbidden, HttpResponseNotFound
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from drf_spectacular.views import SpectacularAPIView
from rest_framework.permissions import AllowAny


def documentation_access(view):
    @never_cache
    @require_safe
    def guarded(request):
        if not settings.API_DOCS_ENABLED:
            return HttpResponseNotFound()
        if not settings.API_DOCS_PUBLIC and not (request.user.is_active and request.user.is_staff):
            return HttpResponseForbidden()
        return view(request)

    return guarded


schema = documentation_access(
    SpectacularAPIView.as_view(authentication_classes=[], permission_classes=[AllowAny])
)


@documentation_access
def swagger(request):
    response = render(request, "api/swagger.html")
    response["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
        "form-action 'self'"
    )
    return response
