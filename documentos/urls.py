from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AsignacionVehiculoViewSet,
    DocumentoViewSet,
    MisDocumentosView,
    ValidarDocumentoView,
    VehiculoViewSet,
)

router = DefaultRouter()
router.register("documentos", DocumentoViewSet, basename="documento")
router.register("vehiculos", VehiculoViewSet, basename="vehiculo")
router.register("asignaciones-vehiculo", AsignacionVehiculoViewSet, basename="asignacion-vehiculo")

urlpatterns = [
    path("mis-documentos/", MisDocumentosView.as_view(), name="mis-documentos"),
    path("documentos/<int:pk>/validar/", ValidarDocumentoView.as_view(), name="validar-documento"),
    path("", include(router.urls)),
]
