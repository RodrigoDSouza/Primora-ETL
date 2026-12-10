from uuid import UUID

from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated

from apps.api.permissions import IsResourceOwner


class OwnedReadOnlyMixin:
    http_method_names = ["get", "head", "options"]
    permission_classes = [IsAuthenticated, IsResourceOwner]

    @method_decorator(never_cache)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)


class UUIDLookupMixin:
    def get_object(self):
        try:
            self.kwargs[self.lookup_url_kwarg or self.lookup_field] = UUID(str(self.kwargs["pk"]))
        except (ValueError, TypeError, AttributeError):
            raise NotFound() from None
        return super().get_object()
