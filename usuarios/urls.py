from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BloquearUsuarioView,
    ConfirmarResetPasswordView,
    CrearUsuarioView,
    EmpresaExternaViewSet,
    ExportarPersonalView,
    ImportarPersonalView,
    MiPerfilView,
    PerfilesVisiblesView,
    PerfilUsuarioViewSet,
    PlantillaImportacionPersonalView,
    SolicitarResetPasswordView,
)
from .views_pactos import (
    ConfirmarPactoDesdeAppView,
    ConsentimientoPactoPublicoView,
    CrearPactoJornadaExternoView,
    FichajeManualExternoViewSet,
    PactoJornadaExternoViewSet,
    PactoVigenteView,
)

router = DefaultRouter()
router.register("perfiles", PerfilUsuarioViewSet, basename="perfil")
router.register("empresas-externas", EmpresaExternaViewSet, basename="empresa-externa")
router.register("pactos-jornada", PactoJornadaExternoViewSet, basename="pacto-jornada")
router.register("fichajes-manuales-externos", FichajeManualExternoViewSet, basename="fichaje-manual-externo")

urlpatterns = [
    path("mi-perfil/", MiPerfilView.as_view(), name="mi-perfil"),
    path("perfiles-visibles/", PerfilesVisiblesView.as_view(), name="perfiles-visibles"),
    path("alta/", CrearUsuarioView.as_view(), name="alta-usuario"),
    path("<int:pk>/bloquear/", BloquearUsuarioView.as_view(), name="bloquear-usuario"),
    path("password/reset/", SolicitarResetPasswordView.as_view(), name="password-reset"),
    path("password/reset/confirmar/", ConfirmarResetPasswordView.as_view(), name="password-reset-confirmar"),
    path("importar/plantilla/", PlantillaImportacionPersonalView.as_view(), name="plantilla-importacion-personal"),
    path("importar/", ImportarPersonalView.as_view(), name="importar-personal"),
    path("exportar/", ExportarPersonalView.as_view(), name="exportar-personal"),

    # Pactos de jornada con externos
    path("pactos-jornada/crear/", CrearPactoJornadaExternoView.as_view(), name="crear-pacto-jornada"),
    path("pactos-jornada/<int:pk>/confirmar/", ConfirmarPactoDesdeAppView.as_view(), name="confirmar-pacto-jornada"),
    path("pactos-jornada/vigente/", PactoVigenteView.as_view(), name="pacto-jornada-vigente"),

    # Enlace público de consentimiento (sin autenticación)
    path(
        "consentimiento-publico/<uuid:token>/",
        ConsentimientoPactoPublicoView.as_view(),
        name="consentimiento-pacto-publico",
    ),

    path("", include(router.urls)),
]
