from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    CategoriaConvenioViewSet,
    CompletarWizardView,
    ConfiguracionAnualViewSet,
    ConfirmarConvenioWizardView,
    ConvenioColectivoViewSet,
    DiaFestivoViewSet,
    EstadoWizardView,
    ExportarResumenHorasView,
    GuardarFestivosWizardView,
    MisHorasView,
    ResumenHorasAnualViewSet,
)

router = DefaultRouter()
router.register("convenios", ConvenioColectivoViewSet, basename="convenio")
router.register("categorias", CategoriaConvenioViewSet, basename="categoria-convenio")
router.register("resumenes-horas", ResumenHorasAnualViewSet, basename="resumen-horas")
router.register("festivos", DiaFestivoViewSet, basename="dia-festivo")
router.register("configuraciones-anuales", ConfiguracionAnualViewSet, basename="configuracion-anual")

urlpatterns = [
    path("mis-horas/", MisHorasView.as_view(), name="mis-horas"),
    path("resumenes-horas/exportar/", ExportarResumenHorasView.as_view(), name="exportar-resumen-horas"),

    # Wizard de configuración inicial/anual
    path("wizard/estado/", EstadoWizardView.as_view(), name="wizard-estado"),
    path("wizard/confirmar-convenio/", ConfirmarConvenioWizardView.as_view(), name="wizard-confirmar-convenio"),
    path("wizard/guardar-festivos/", GuardarFestivosWizardView.as_view(), name="wizard-guardar-festivos"),
    path("wizard/completar/", CompletarWizardView.as_view(), name="wizard-completar"),

    path("", include(router.urls)),
]
