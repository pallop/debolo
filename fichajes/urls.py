from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    EditarFichajeView,
    ExportarFichajesView,
    FichajeAdminViewSet,
    MisFichajesView,
    RegistrarFichajeView,
)

router = DefaultRouter()
router.register("admin", FichajeAdminViewSet, basename="fichaje-admin")

urlpatterns = [
    path("registrar/", RegistrarFichajeView.as_view(), name="registrar-fichaje"),
    path("mis-fichajes/", MisFichajesView.as_view(), name="mis-fichajes"),
    path("<int:pk>/editar/", EditarFichajeView.as_view(), name="editar-fichaje"),
    path("exportar/", ExportarFichajesView.as_view(), name="exportar-fichajes"),
    path("", include(router.urls)),
]
