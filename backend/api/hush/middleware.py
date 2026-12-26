"""Remove network identifiers from the Django request object immediately."""


class NoIpMiddleware:
    """Discard IP / user-agent headers before any application code can read them."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        for key in (
            "REMOTE_ADDR",
            "HTTP_X_FORWARDED_FOR",
            "HTTP_X_REAL_IP",
            "HTTP_X_CLIENT_IP",
            "HTTP_USER_AGENT",
        ):
            request.META.pop(key, None)
        return self.get_response(request)
