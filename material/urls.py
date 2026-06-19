from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AsignarMaterialEventoView,
    CategoriaMaterialViewSet,
    ExportarMaterialView,
    ImportarMaterialView,
    MaterialDeEventoViewSet,
    MaterialViewSet,
    PlantillaImportacionMaterialView,
    ProveedorAlquilerViewSet,
    ProveedorHabitualMaterialViewSet,
)

router = DefaultRouter()
router.register("categorias", CategoriaMaterialViewSet, basename="categoria-material")
router.register("material", MaterialViewSet, basename="material")
router.register("proveedores-alquiler", ProveedorAlquilerViewSet, basename="proveedor-alquiler")
router.register("proveedores-habituales", ProveedorHabitualMaterialViewSet, basename="proveedor-habitual")
router.register("material-evento", MaterialDeEventoViewSet, basename="material-evento")

urlpatterns = [
    path("importar/plantilla/", PlantillaImportacionMaterialView.as_view(), name="plantilla-importacion-material"),
    path("importar/", ImportarMaterialView.as_view(), name="importar-material"),
    path("exportar/", ExportarMaterialView.as_view(), name="exportar-material"),
    path(
        "eventos/<int:evento_id>/asignar-material/",
        AsignarMaterialEventoView.as_view(),
        name="asignar-material-evento",
    ),
    path("", include(router.urls)),
]
