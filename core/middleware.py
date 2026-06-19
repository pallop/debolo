import threading

_local = threading.local()


class AuditoriaMiddleware:
    """
    Middleware sencillo que guarda la IP del cliente en una variable
    thread-local para que las señales/serializers de auditoría puedan
    acceder a ella sin tener que pasar el request explícitamente.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _local.ip_address = self._obtener_ip(request)
        _local.usuario = getattr(request, "user", None)
        try:
            response = self.get_response(request)
        finally:
            _local.ip_address = None
            _local.usuario = None
        return response

    @staticmethod
    def _obtener_ip(request):
        x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        if x_forwarded_for:
            return x_forwarded_for.split(",")[0].strip()
        return request.META.get("REMOTE_ADDR")


def get_current_ip():
    return getattr(_local, "ip_address", None)


def get_current_user():
    return getattr(_local, "usuario", None)
