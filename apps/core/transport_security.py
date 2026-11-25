from django.conf import settings

from .login_security import parse_address

VERIFIED_HTTPS_META = "PRIMORA_VERIFIED_PROXY_HTTPS"


class VerifiedProxyHTTPSMiddleware:
    """Translate an exact scheme from an explicitly trusted immediate peer."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # WhiteNoise can respond before CommonMiddleware gets to validate the host.
        request.get_host()
        request.META.pop(VERIFIED_HTTPS_META, None)
        networks = settings.HTTPS_PROXY_NETWORKS
        if networks and request.META.get("HTTP_X_FORWARDED_PROTO") == "https":
            peer = parse_address(request.META.get("REMOTE_ADDR"))
            if peer is not None and any(peer in network for network in networks):
                request.META[VERIFIED_HTTPS_META] = "https"
        return self.get_response(request)
