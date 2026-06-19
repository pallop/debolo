from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AsignacionEventoViewSet,
    AsignarPersonalEnBloqueView,
    AsignarVacacionesEnBloqueView,
    BloqueoCalendarioViewSet,
    BloqueosVisiblesView,
    CambiarFaseEventoView,
    ChecklistItemEventoViewSet,
    ClonarEventoView,
    DisponibilidadNoLaboralViewSet,
    EventoTrabajoViewSet,
    ExportarEventosView,
    GeoZonaViewSet,
    ImportarEventosView,
    IrregularidadViewSet,
    MemoriaEventoViewSet,
    MisEventosView,
    MisRolesHabilitadosView,
    MoverPersonalView,
    PlantillaImportacionEventosView,
    PlantillasEventoView,
    ProyectoViewSet,
    ResolverIrregularidadView,
    ResolverSolicitudAusenciaView,
    ResumenIrregularidadesView,
    RolHabilitadoViewSet,
    RolProduccionViewSet,
    SolicitudAusenciaViewSet,
    SugerirPersonalView,
)
from .views_google import (
    GoogleCalendarCallbackView,
    GoogleCalendarConectarView,
    GoogleCalendarDesconectarView,
    GoogleCalendarEstadoView,
    GoogleCalendarSincronizarAhoraView,
)

router = DefaultRouter()
router.register("geozonas", GeoZonaViewSet, basename="geozona")
router.register("proyectos", ProyectoViewSet, basename="proyecto")
router.register("roles", RolProduccionViewSet, basename="rol-produccion")
router.register("roles-habilitados", RolHabilitadoViewSet, basename="rol-habilitado")
router.register("no-disponibilidad", DisponibilidadNoLaboralViewSet, basename="no-disponibilidad")
router.register("eventos", EventoTrabajoViewSet, basename="evento")
router.register("asignaciones", AsignacionEventoViewSet, basename="asignacion")
router.register("bloqueos", BloqueoCalendarioViewSet, basename="bloqueo")
router.register("solicitudes-ausencia", SolicitudAusenciaViewSet, basename="solicitud-ausencia")
router.register("irregularidades", IrregularidadViewSet, basename="irregularidad")
router.register("checklist", ChecklistItemEventoViewSet, basename="checklist-evento")
router.register("memorias", MemoriaEventoViewSet, basename="memoria-evento")

urlpatterns = [
    path("mis-eventos/", MisEventosView.as_view(), name="mis-eventos"),
    path("mis-roles-habilitados/", MisRolesHabilitadosView.as_view(), name="mis-roles-habilitados"),
    path("bloqueos-visibles/", BloqueosVisiblesView.as_view(), name="bloqueos-visibles"),
    path("mover-personal/", MoverPersonalView.as_view(), name="mover-personal"),
    path("asignar-personal-bloque/", AsignarPersonalEnBloqueView.as_view(), name="asignar-personal-bloque"),
    path("asignar-vacaciones-bloque/", AsignarVacacionesEnBloqueView.as_view(), name="asignar-vacaciones-bloque"),
    path("plantillas-evento/", PlantillasEventoView.as_view(), name="plantillas-evento"),
    path("eventos/<int:pk>/cambiar-fase/", CambiarFaseEventoView.as_view(), name="cambiar-fase-evento"),
    path("eventos/<int:pk>/sugerir-personal/", SugerirPersonalView.as_view(), name="sugerir-personal"),
    path("eventos/<int:pk>/clonar/", ClonarEventoView.as_view(), name="clonar-evento"),
    path(
        "solicitudes-ausencia/<int:pk>/resolver/",
        ResolverSolicitudAusenciaView.as_view(),
        name="resolver-solicitud-ausencia",
    ),
    path("irregularidades/<int:pk>/resolver/", ResolverIrregularidadView.as_view(), name="resolver-irregularidad"),
    path("irregularidades/resumen/", ResumenIrregularidadesView.as_view(), name="resumen-irregularidades"),
    path("importar/plantilla/", PlantillaImportacionEventosView.as_view(), name="plantilla-importacion-eventos"),
    path("importar/", ImportarEventosView.as_view(), name="importar-eventos"),
    path("exportar/", ExportarEventosView.as_view(), name="exportar-eventos"),

    # Google Calendar
    path("google/conectar/", GoogleCalendarConectarView.as_view(), name="google-calendar-conectar"),
    path("google/callback/", GoogleCalendarCallbackView.as_view(), name="google-calendar-callback"),
    path("google/estado/", GoogleCalendarEstadoView.as_view(), name="google-calendar-estado"),
    path("google/desconectar/", GoogleCalendarDesconectarView.as_view(), name="google-calendar-desconectar"),
    path("google/sincronizar/", GoogleCalendarSincronizarAhoraView.as_view(), name="google-calendar-sincronizar"),

    path("", include(router.urls)),
]
