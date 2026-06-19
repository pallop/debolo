from django.urls import path
from . import views_actualizador as views

urlpatterns = [
    path("",              views.panel,          name="actualizador_panel"),
    path("api/estado/",   views.api_estado,     name="actualizador_estado"),
    path("api/actualizar/", views.api_actualizar, name="actualizador_run"),
]
