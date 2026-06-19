from django.conf import settings
from django.http import HttpResponseRedirect


class SetupMiddleware:
    """
    Redirige todas las peticiones a /setup/ mientras el sistema
    no esté configurado (SETUP_MODE=True en settings).
    Una vez completada la instalación y reiniciado Gunicorn,
    este middleware se vuelve completamente transparente.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if getattr(settings, "SETUP_MODE", False):
            if not request.path.startswith("/setup/"):
                return HttpResponseRedirect("/setup/")
        return self.get_response(request)
