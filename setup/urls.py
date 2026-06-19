from django.urls import path
from . import views

urlpatterns = [
    path("",                    views.wizard,          name="setup_wizard"),
    path("api/generar-clave/",  views.api_generar_clave),
    path("api/comprobar-bd/",   views.api_comprobar_bd),
    path("api/instalar/",       views.api_instalar),
    path("api/log/",            views.api_log),
]
