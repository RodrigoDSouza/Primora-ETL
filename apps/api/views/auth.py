"""Session REST authentication; password verification remains Django's responsibility."""

from django.contrib.auth import login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.middleware.csrf import get_token, rotate_token
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from apps.api.parsers import StrictJSONParser
from apps.api.serializers.common import UserSummarySerializer

PUBLIC_PERMISSIONS = ("etl.view_all_audit",)


def public_user(user):
    return {
        **UserSummarySerializer(user).data,
        "permissoes": [
            permission for permission in PUBLIC_PERMISSIONS if user.has_perm(permission)
        ],
    }


class CsrfRequiredSessionAuthentication(SessionAuthentication):
    def authenticate(self, request):
        result = super().authenticate(request)
        # DRF normally checks CSRF only for authenticated sessions. Login must
        # also reject anonymous requests lacking Django's token/origin checks.
        if result is None and request.method not in SAFE_METHODS:
            self.enforce_csrf(request)
        return result

    def enforce_csrf(self, request):
        try:
            super().enforce_csrf(request)
        except PermissionDenied:
            raise PermissionDenied("Verificacao CSRF recusada.") from None


class LoginThrottle(SimpleRateThrottle):
    scope = "auth_login"
    rate = "10/min"

    def get_cache_key(self, request, view):
        if request.method != "POST":
            return None
        # Trust only the direct peer. Proxy headers require deployment-specific trust.
        return self.cache_format % {
            "scope": self.scope,
            "ident": request.META.get("REMOTE_ADDR", ""),
        }


class LoginInputSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150, trim_whitespace=False)
    password = serializers.CharField(max_length=1024, trim_whitespace=False, write_only=True)

    def to_internal_value(self, data):
        if isinstance(data, dict) and set(data) - set(self.fields):
            raise serializers.ValidationError({"detail": "Campos nao permitidos."})
        return super().to_internal_value(data)


@method_decorator(never_cache, name="dispatch")
class SessionView(APIView):
    authentication_classes = [CsrfRequiredSessionAuthentication]
    http_method_names = ["get", "head", "options"]


class MeView(SessionView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"usuario": public_user(request.user)})


class CsrfView(SessionView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrf_token": get_token(request)})


class LoginView(SessionView):
    permission_classes = [AllowAny]
    http_method_names = ["post", "options"]
    parser_classes = [StrictJSONParser]
    throttle_classes = [LoginThrottle]

    def post(self, request):
        serializer = LoginInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        form = AuthenticationForm(request=request._request, data=serializer.validated_data)
        if not form.is_valid():
            return Response({"detail": "Credenciais invalidas."}, status=400)
        user = form.get_user()
        login(request._request, user)
        return Response({"usuario": public_user(user), "csrf_token": get_token(request)})


class LogoutView(SessionView):
    permission_classes = [AllowAny]
    http_method_names = ["post", "options"]

    def post(self, request):
        logout(request._request)
        rotate_token(request)
        return Response(status=204)
