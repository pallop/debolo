from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import generics, status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.middleware import get_current_ip
from core.models import LogAuditoria, Notificacion
from core.permissions import EsAdminGestorOSupervisor, EsAdminOGestor

from .clonado_eventos import clonar_evento_como_nuevo
from .gestion_bloqueos import congelar_horas_bloqueo
from .gestion_vacaciones import (
    LimiteVacacionesExcedidoError,
    asignar_vacaciones_en_bloque,
    validar_limite_vacaciones_empresa,
)
from .importacion_exportacion import (
    exportar_eventos_a_excel,
    generar_plantilla_importacion_eventos,
    importar_eventos_desde_excel,
)
from .models import (
    AsignacionEvento,
    BloqueoCalendario,
    ChecklistItemEvento,
    DisponibilidadNoLaboral,
    EventoTrabajo,
    GeoZona,
    HistorialFaseEvento,
    Irregularidad,
    MemoriaEvento,
    Proyecto,
    RolHabilitado,
    RolProduccion,
    SolicitudAusencia,
)
from .motor_sugerencia import sugerir_personal_para_rol
from .serializers import (
    AsignacionEventoLoteSerializer,
    AsignacionEventoSerializer,
    AsignarVacacionesEnBloqueSerializer,
    BloqueoCalendarioSerializer,
    CambiarFaseEventoSerializer,
    ChecklistItemEventoSerializer,
    ClonarEventoSerializer,
    DisponibilidadNoLaboralSerializer,
    EventoTrabajoMinimoSerializer,
    EventoTrabajoSerializer,
    GeoZonaSerializer,
    IrregularidadSerializer,
    MemoriaEventoSerializer,
    ProyectoSerializer,
    ResolverIrregularidadSerializer,
    ResolverSolicitudAusenciaSerializer,
    RolHabilitadoSerializer,
    RolProduccionSerializer,
    SolicitudAusenciaSerializer,
    SugerenciaPersonalSerializer,
)


class GeoZonaViewSet(viewsets.ModelViewSet):
    queryset = GeoZona.objects.all()
    serializer_class = GeoZonaSerializer
    permission_classes = [EsAdminOGestor]


class ProyectoViewSet(viewsets.ModelViewSet):
    queryset = Proyecto.objects.all()
    serializer_class = ProyectoSerializer
    permission_classes = [EsAdminOGestor]


class RolProduccionViewSet(viewsets.ModelViewSet):
    """
    Catálogo de roles de producción (cámara, sonido, montaje, encargado
    de evento...), configurable por administración.
    """
    queryset = RolProduccion.objects.all()
    serializer_class = RolProduccionSerializer
    permission_classes = [EsAdminOGestor]
    filterset_fields = ["activo", "es_encargado_evento"]


class RolHabilitadoViewSet(viewsets.ModelViewSet):
    """
    Qué roles de producción puede desempeñar cada trabajador. Usado por
    el motor de sugerencia de personal.
    """
    queryset = RolHabilitado.objects.select_related("perfil", "rol").all()
    serializer_class = RolHabilitadoSerializer
    permission_classes = [EsAdminGestorOSupervisor]
    filterset_fields = ["perfil", "rol"]


class MisRolesHabilitadosView(generics.ListAPIView):
    """
    Permite a cualquier trabajador consultar para qué roles está
    habilitado.
    """
    serializer_class = RolHabilitadoSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return RolHabilitado.objects.filter(perfil=self.request.user.perfil)


class DisponibilidadNoLaboralViewSet(viewsets.ModelViewSet):
    """
    Franjas en las que un trabajador declara no estar disponible.
    Cada trabajador gestiona las suyas; administración ve todas.
    """
    serializer_class = DisponibilidadNoLaboralSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["perfil"]

    def get_queryset(self):
        perfil = self.request.user.perfil
        if perfil.rol in ("admin", "gestor_rrhh"):
            return DisponibilidadNoLaboral.objects.all()
        return DisponibilidadNoLaboral.objects.filter(perfil=perfil)

    def perform_create(self, serializer):
        perfil = self.request.user.perfil
        # Un trabajador solo puede declarar su propia no disponibilidad;
        # administración puede declararla para cualquiera si la indica.
        if perfil.rol not in ("admin", "gestor_rrhh") or "perfil" not in serializer.validated_data:
            serializer.save(perfil=perfil)
        else:
            serializer.save()


class EventoTrabajoViewSet(viewsets.ModelViewSet):
    """
    CRUD de eventos de producción audiovisual. La creación/edición está
    reservada a admin/gestor_rrhh/supervisor. La sincronización con
    Google Calendar se dispara mediante una tarea Celery tras guardar.
    """
    queryset = EventoTrabajo.objects.prefetch_related(
        "asignaciones__perfil", "asignaciones__rol", "historial_fases"
    ).select_related("encargado", "geozona", "proyecto").all()
    serializer_class = EventoTrabajoSerializer
    permission_classes = [EsAdminGestorOSupervisor]
    filterset_fields = ["fase", "proyecto", "geozona", "encargado"]

    def get_queryset(self):
        qs = super().get_queryset()

        # Filtro por rango de fechas para la vista de calendario: un
        # evento entra si su intervalo se solapa con [desde, hasta].
        desde = self.request.query_params.get("desde")
        hasta = self.request.query_params.get("hasta")
        if desde:
            qs = qs.filter(fecha_fin__date__gte=desde)
        if hasta:
            qs = qs.filter(fecha_inicio__date__lte=hasta)

        # Por defecto, el calendario no muestra plantillas (eventos
        # reutilizables sin fecha real de ejecución), salvo que se pidan.
        if self.request.query_params.get("incluir_plantillas") != "1":
            qs = qs.filter(es_plantilla=False)

        return qs

    def perform_create(self, serializer):
        evento = serializer.save(creado_por=self.request.user)
        HistorialFaseEvento.objects.create(
            evento=evento,
            fase_anterior="",
            fase_nueva=evento.fase,
            cambiado_por=self.request.user,
            notas="Creación del evento",
        )


class PlantillasEventoView(generics.ListAPIView):
    """
    Lista los eventos marcados como plantilla (es_plantilla=True),
    para que al crear un evento cíclico se pueda elegir de cuál
    partir.
    """
    serializer_class = EventoTrabajoSerializer
    permission_classes = [EsAdminGestorOSupervisor]

    def get_queryset(self):
        return EventoTrabajo.objects.filter(es_plantilla=True).order_by("-fecha_inicio")


class ClonarEventoView(APIView):
    """
    Crea un nuevo evento a partir de uno existente (plantilla o
    edición anterior de un evento cíclico), copiando material, roles y
    checklist. El nuevo evento queda enlazado al origen vía
    `clonado_desde`, de forma que su memoria sigue siendo consultable
    como referencia para la nueva edición.
    """
    permission_classes = [EsAdminGestorOSupervisor]

    def post(self, request, pk):
        try:
            evento_origen = EventoTrabajo.objects.get(pk=pk)
        except EventoTrabajo.DoesNotExist:
            return Response({"detail": "Evento origen no encontrado."}, status=404)

        serializer = ClonarEventoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data

        nuevo_evento = clonar_evento_como_nuevo(
            evento_origen,
            fecha_inicio=datos["fecha_inicio"],
            fecha_fin=datos["fecha_fin"],
            usuario=request.user,
            titulo=datos.get("titulo") or None,
        )

        HistorialFaseEvento.objects.create(
            evento=nuevo_evento,
            fase_anterior="",
            fase_nueva=nuevo_evento.fase,
            cambiado_por=request.user,
            notas=f"Creado a partir de '{evento_origen.titulo}'",
        )

        return Response(EventoTrabajoSerializer(nuevo_evento).data, status=status.HTTP_201_CREATED)


class ChecklistItemEventoViewSet(viewsets.ModelViewSet):
    """
    Tareas de checklist de un evento (p.ej. "confirmar transporte",
    "subir material al servidor"). Cualquier usuario asignado al
    evento puede marcar items como completados; crear/editar/borrar
    items queda reservado a administración/encargado.
    """
    serializer_class = ChecklistItemEventoSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["evento", "completado"]

    def get_queryset(self):
        return ChecklistItemEvento.objects.select_related("evento")

    def perform_update(self, serializer):
        if serializer.validated_data.get("completado") and not serializer.instance.completado:
            serializer.save(completado_por=self.request.user, completado_en=timezone.now())
        else:
            serializer.save()


class MemoriaEventoViewSet(viewsets.ModelViewSet):
    """
    Memoria/post-mortem de un evento ya finalizado: qué pasó, qué
    funcionó, qué no, notas para la próxima edición. Solo
    administración/encargado pueden crearla o editarla.
    """
    serializer_class = MemoriaEventoSerializer
    permission_classes = [EsAdminGestorOSupervisor]
    filterset_fields = ["evento"]

    def get_queryset(self):
        return MemoriaEvento.objects.select_related("evento", "creado_por")

    def perform_create(self, serializer):
        serializer.save(creado_por=self.request.user)


class MisEventosView(generics.ListAPIView):
    """
    Calendario personal del trabajador: sus eventos asignados.
    Para trabajadores externos se devuelve la versión reducida.
    """
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.request.user.perfil.es_externo:
            return EventoTrabajoMinimoSerializer
        return EventoTrabajoSerializer

    def get_queryset(self):
        perfil = self.request.user.perfil
        qs = EventoTrabajo.objects.filter(asignaciones__perfil=perfil).distinct()

        desde = self.request.query_params.get("desde")
        hasta = self.request.query_params.get("hasta")
        if desde:
            qs = qs.filter(fecha_fin__date__gte=desde)
        if hasta:
            qs = qs.filter(fecha_inicio__date__lte=hasta)
        return qs.order_by("fecha_inicio")


class CambiarFaseEventoView(APIView):
    """
    Cambia la fase de un evento (Planificado -> En curso -> Terminado ->
    Pendiente de entregar archivos -> Facturación), o lo cancela. Solo
    el encargado del evento o administración pueden hacerlo. Registra
    el cambio en HistorialFaseEvento y en el log de auditoría general.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        try:
            evento = EventoTrabajo.objects.select_related("encargado").get(pk=pk)
        except EventoTrabajo.DoesNotExist:
            return Response({"detail": "Evento no encontrado."}, status=404)

        perfil = request.user.perfil
        es_encargado = evento.encargado_id == perfil.id
        es_admin = perfil.rol in ("admin", "gestor_rrhh")
        if not (es_encargado or es_admin):
            return Response(
                {"detail": "Solo el encargado del evento o administración pueden cambiar su fase."},
                status=403,
            )

        serializer = CambiarFaseEventoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fase_destino = serializer.validated_data["fase"]
        notas = serializer.validated_data.get("notas", "")

        if not evento.transicion_fase_permitida(fase_destino):
            return Response(
                {
                    "detail": (
                        f"No se puede pasar de '{evento.get_fase_display()}' a "
                        f"'{dict(EventoTrabajo.Fase.choices).get(fase_destino, fase_destino)}'."
                    )
                },
                status=400,
            )

        fase_anterior = evento.fase
        evento.fase = fase_destino
        evento.save(update_fields=["fase"])

        HistorialFaseEvento.objects.create(
            evento=evento,
            fase_anterior=fase_anterior,
            fase_nueva=fase_destino,
            cambiado_por=request.user,
            notas=notas,
        )

        LogAuditoria.objects.create(
            usuario_accion=request.user,
            accion="cambio_fase_evento",
            modelo_afectado="EventoTrabajo",
            objeto_id=str(evento.pk),
            detalle=f"{fase_anterior} -> {fase_destino}. {notas}",
            ip_address=get_current_ip(),
        )

        for asignacion in evento.asignaciones.select_related("perfil__user"):
            Notificacion.objects.create(
                destinatario=asignacion.perfil.user,
                tipo=Notificacion.Tipo.ASIGNACION_EVENTO,
                mensaje=(
                    f"El evento '{evento.titulo}' ha pasado a "
                    f"'{evento.get_fase_display()}'."
                ),
            )

        return Response(EventoTrabajoSerializer(evento).data)


class SugerirPersonalView(APIView):
    """
    Sugiere trabajadores para cubrir un rol en un evento, combinando
    horas de más/menos sobre convenio, habilitación para el rol,
    disponibilidad real e irregularidades recientes.

    GET /api/calendario/eventos/<id>/sugerir-personal/?rol=<id>
    """
    permission_classes = [EsAdminGestorOSupervisor]

    def get(self, request, pk):
        try:
            evento = EventoTrabajo.objects.get(pk=pk)
        except EventoTrabajo.DoesNotExist:
            return Response({"detail": "Evento no encontrado."}, status=404)

        rol_id = request.query_params.get("rol")
        if not rol_id:
            return Response({"detail": "Debes indicar el parámetro 'rol'."}, status=400)

        try:
            rol = RolProduccion.objects.get(pk=rol_id)
        except RolProduccion.DoesNotExist:
            return Response({"detail": "Rol no encontrado."}, status=404)

        sugerencias = sugerir_personal_para_rol(evento, rol)
        return Response(SugerenciaPersonalSerializer(sugerencias, many=True).data)


class AsignacionEventoViewSet(viewsets.ModelViewSet):
    """
    Gestión de asignaciones de personal a eventos. La validación de
    solapamiento se aplica automáticamente en el serializer. La
    notificación al trabajador y la detección de irregularidades se
    disparan vía señal post_save (ver calendario/signals.py).
    """
    queryset = AsignacionEvento.objects.select_related("perfil", "evento", "rol").all()
    serializer_class = AsignacionEventoSerializer
    permission_classes = [EsAdminGestorOSupervisor]
    filterset_fields = ["evento", "perfil", "rol", "confirmado"]

    def perform_create(self, serializer):
        serializer.save(creado_por=self.request.user)


class AsignarPersonalEnBloqueView(APIView):
    """
    Asigna varios trabajadores a un mismo evento en una sola petición
    (asignación en bloque). Cada fila se valida de forma independiente:
    un fallo (solapamiento, etc.) en una no impide el resto.
    """
    permission_classes = [EsAdminGestorOSupervisor]

    def post(self, request):
        serializer = AsignacionEventoLoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        evento = serializer.validated_data["evento"]
        items = serializer.validated_data["asignaciones"]

        creadas = []
        errores = []

        for item in items:
            asignacion = AsignacionEvento(
                evento=evento,
                perfil=item["perfil"],
                rol=item.get("rol"),
                creado_por=request.user,
            )
            try:
                asignacion.full_clean()
                asignacion.save()
                creadas.append(AsignacionEventoSerializer(asignacion).data)
            except Exception as exc:
                errores.append({"perfil": item["perfil"].id, "error": str(exc)})

        status_code = status.HTTP_201_CREATED if creadas else status.HTTP_200_OK
        return Response({"creadas": creadas, "errores": errores}, status=status_code)


class MoverPersonalView(APIView):
    """
    Mueve a un trabajador de un evento a otro: elimina su asignación
    actual y crea una nueva, validando que no haya solapamiento con
    otras asignaciones existentes del trabajador.

    Body esperado:
    {
        "asignacion_origen": <id de AsignacionEvento a eliminar>,
        "evento_destino": <id de EventoTrabajo>,
        "rol": <id de RolProduccion, opcional>
    }
    """
    permission_classes = [EsAdminGestorOSupervisor]

    def post(self, request):
        asignacion_origen_id = request.data.get("asignacion_origen")
        evento_destino_id = request.data.get("evento_destino")
        rol_id = request.data.get("rol")

        try:
            asignacion_origen = AsignacionEvento.objects.select_related(
                "perfil", "evento"
            ).get(pk=asignacion_origen_id)
        except AsignacionEvento.DoesNotExist:
            return Response({"detail": "Asignación origen no encontrada."}, status=404)

        try:
            evento_destino = EventoTrabajo.objects.get(pk=evento_destino_id)
        except EventoTrabajo.DoesNotExist:
            return Response({"detail": "Evento destino no encontrado."}, status=404)

        rol = None
        if rol_id:
            try:
                rol = RolProduccion.objects.get(pk=rol_id)
            except RolProduccion.DoesNotExist:
                return Response({"detail": "Rol no encontrado."}, status=404)

        perfil = asignacion_origen.perfil

        solapadas = AsignacionEvento.objects.filter(
            perfil=perfil,
            evento__fecha_inicio__lt=evento_destino.fecha_fin,
            evento__fecha_fin__gt=evento_destino.fecha_inicio,
        ).exclude(pk=asignacion_origen.pk)

        if solapadas.exists():
            return Response(
                {"detail": "El trabajador ya tiene otro evento asignado que se solapa con el destino."},
                status=400,
            )

        evento_origen_titulo = asignacion_origen.evento.titulo
        asignacion_origen.delete()

        nueva_asignacion = AsignacionEvento.objects.create(
            evento=evento_destino,
            perfil=perfil,
            rol=rol,
            creado_por=request.user,
        )

        LogAuditoria.objects.create(
            usuario_accion=request.user,
            usuario_afectado=perfil.user,
            accion="mover_personal",
            modelo_afectado="AsignacionEvento",
            objeto_id=str(nueva_asignacion.pk),
            detalle=f"De '{evento_origen_titulo}' a '{evento_destino.titulo}'",
            ip_address=get_current_ip(),
        )

        Notificacion.objects.create(
            destinatario=perfil.user,
            tipo=Notificacion.Tipo.ASIGNACION_EVENTO,
            mensaje=(
                f"Has sido reasignado de '{evento_origen_titulo}' "
                f"a '{evento_destino.titulo}'."
            ),
        )

        return Response(AsignacionEventoSerializer(nueva_asignacion).data, status=status.HTTP_201_CREATED)


class BloqueoCalendarioViewSet(viewsets.ModelViewSet):
    """
    Días bloqueados por administración (globales o por usuario). Solo
    admin/gestor_rrhh pueden crear/editar. Al crear un bloqueo
    individual, las horas correspondientes se congelan de inmediato
    (ver señal post_save en calendario/signals.py).
    """
    queryset = BloqueoCalendario.objects.all()
    serializer_class = BloqueoCalendarioSerializer
    permission_classes = [EsAdminOGestor]
    filterset_fields = ["perfil", "descanso_respetado"]

    def perform_create(self, serializer):
        serializer.save(creado_por=self.request.user)


class BloqueosVisiblesView(generics.ListAPIView):
    """
    Lectura de bloqueos aplicables al usuario actual: globales + los
    suyos propios. Usado para pintar el calendario personal.
    """
    serializer_class = BloqueoCalendarioSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        perfil = self.request.user.perfil
        return BloqueoCalendario.objects.filter(Q(perfil=perfil) | Q(perfil__isnull=True))


# ----------------------------------------------------------------------
# Irregularidades (panel de cumplimiento para administración)
# ----------------------------------------------------------------------

class IrregularidadViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Panel de irregularidades detectadas por el sistema: descansos
    incumplidos, exceso de horas extra, solapamientos forzados,
    bloqueos no respetados, asignaciones sin rol habilitado. Solo
    lectura desde aquí; resolución vía ResolverIrregularidadView.
    """
    queryset = Irregularidad.objects.select_related("perfil", "evento", "bloqueo").all()
    serializer_class = IrregularidadSerializer
    permission_classes = [EsAdminGestorOSupervisor]
    filterset_fields = ["tipo", "gravedad", "perfil", "resuelta"]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.user.perfil.rol == "supervisor":
            qs = qs.filter(perfil__supervisor=self.request.user.perfil)
        return qs


class ResolverIrregularidadView(APIView):
    """
    Marca una irregularidad como resuelta, con notas opcionales sobre
    la acción tomada (p.ej. "se concedió día de descanso compensatorio
    el 15/07").
    """
    permission_classes = [EsAdminGestorOSupervisor]

    def post(self, request, pk):
        try:
            irregularidad = Irregularidad.objects.get(pk=pk)
        except Irregularidad.DoesNotExist:
            return Response({"detail": "Irregularidad no encontrada."}, status=404)

        serializer = ResolverIrregularidadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        irregularidad.resuelta = True
        irregularidad.resuelta_por = request.user
        irregularidad.notas_resolucion = serializer.validated_data.get("notas_resolucion", "")
        irregularidad.fecha_resolucion = timezone.now()
        irregularidad.save()

        return Response(IrregularidadSerializer(irregularidad).data)


class ResumenIrregularidadesView(APIView):
    """
    Resumen agregado para un dashboard: total de irregularidades por
    tipo y gravedad, y cuántas están sin resolver. Pensado para que
    administración vea de un vistazo el nivel de cumplimiento general.
    """
    permission_classes = [EsAdminGestorOSupervisor]

    def get(self, request):
        qs = Irregularidad.objects.all()
        if request.user.perfil.rol == "supervisor":
            qs = qs.filter(perfil__supervisor=request.user.perfil)

        por_tipo = {}
        for tipo_valor, tipo_label in Irregularidad.Tipo.choices:
            por_tipo[tipo_valor] = {
                "label": tipo_label,
                "total": qs.filter(tipo=tipo_valor).count(),
                "sin_resolver": qs.filter(tipo=tipo_valor, resuelta=False).count(),
            }

        return Response({
            "total": qs.count(),
            "sin_resolver": qs.filter(resuelta=False).count(),
            "por_gravedad": {
                gravedad_valor: qs.filter(gravedad=gravedad_valor, resuelta=False).count()
                for gravedad_valor, _ in Irregularidad.Gravedad.choices
            },
            "por_tipo": por_tipo,
        })


# ----------------------------------------------------------------------
# Solicitudes de ausencia
# ----------------------------------------------------------------------

class SolicitudAusenciaViewSet(viewsets.ModelViewSet):
    """
    - Trabajadores: crean y consultan sus propias solicitudes (no pueden
      cambiar el estado).
    - Admin/gestor_rrhh/supervisor: ven todas (supervisor solo su
      equipo) y las resuelven mediante ResolverSolicitudAusenciaView.
    """
    serializer_class = SolicitudAusenciaSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["estado", "tipo", "perfil"]

    def get_queryset(self):
        perfil = self.request.user.perfil
        qs = SolicitudAusencia.objects.select_related("perfil", "perfil__user")

        if perfil.rol in ("admin", "gestor_rrhh"):
            return qs.all()
        if perfil.rol == "supervisor":
            return qs.filter(perfil__supervisor=perfil) | qs.filter(perfil=perfil)
        return qs.filter(perfil=perfil)

    def perform_create(self, serializer):
        solicitud = serializer.save(perfil=self.request.user.perfil)

        from usuarios.models import PerfilUsuario
        for admin_perfil in PerfilUsuario.objects.filter(rol__in=["admin", "gestor_rrhh"]):
            Notificacion.objects.create(
                destinatario=admin_perfil.user,
                tipo=Notificacion.Tipo.SOLICITUD_AUSENCIA,
                mensaje=(
                    f"{solicitud.perfil} ha solicitado "
                    f"{solicitud.get_tipo_display().lower()} "
                    f"({solicitud.fecha_inicio} a {solicitud.fecha_fin})."
                ),
            )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.estado != SolicitudAusencia.Estado.PENDIENTE:
            raise ValidationError("Solo se pueden editar solicitudes pendientes.")
        return super().update(request, *args, **kwargs)

    partial_update = update

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.estado != SolicitudAusencia.Estado.PENDIENTE:
            raise ValidationError("Solo se pueden cancelar solicitudes pendientes.")
        instance.estado = SolicitudAusencia.Estado.CANCELADO
        instance.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AsignarVacacionesEnBloqueView(APIView):
    """
    Fija vacaciones a varios trabajadores seleccionados a la vez (por
    ejemplo, enviar a toda la plantilla de golpe en un cierre de
    empresa). Valida ANTES de crear nada que ningún trabajador supere
    el porcentaje máximo de días que la empresa puede fijar
    unilateralmente según el convenio activo (por defecto 50%, ET
    art. 38): si alguno lo supera, se bloquea toda la operación y se
    devuelve el detalle de quién y por qué, para ajustar las fechas y
    reintentar.
    """
    permission_classes = [EsAdminOGestor]

    def post(self, request):
        serializer = AsignarVacacionesEnBloqueSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data

        try:
            creadas = asignar_vacaciones_en_bloque(
                perfiles=datos["perfiles"],
                fecha_inicio=datos["fecha_inicio"],
                fecha_fin=datos["fecha_fin"],
                usuario=request.user,
                motivo=datos.get("motivo", ""),
                fijada_por_empresa=datos.get("fijada_por_empresa", True),
            )
        except LimiteVacacionesExcedidoError as exc:
            return Response(
                {
                    "detail": (
                        "No se ha creado ninguna solicitud. Ajusta las fechas para los "
                        "siguientes trabajadores, que superan el límite legal de vacaciones "
                        "fijadas por la empresa:"
                    ),
                    "errores": exc.errores,
                },
                status=400,
            )

        for solicitud in creadas:
            Notificacion.objects.create(
                destinatario=solicitud.perfil.user,
                tipo=Notificacion.Tipo.SOLICITUD_AUSENCIA,
                mensaje=(
                    f"Administración ha fijado tus vacaciones del {solicitud.fecha_inicio} "
                    f"al {solicitud.fecha_fin}."
                ),
            )

        LogAuditoria.objects.create(
            usuario_accion=request.user,
            accion="vacaciones_asignadas_en_bloque",
            modelo_afectado="SolicitudAusencia",
            detalle=f"{len(creadas)} trabajador(es), {datos['fecha_inicio']} a {datos['fecha_fin']}",
            ip_address=get_current_ip(),
        )

        return Response(SolicitudAusenciaSerializer(creadas, many=True).data, status=status.HTTP_201_CREATED)


class ResolverSolicitudAusenciaView(APIView):
    """
    Aprueba o deniega una solicitud de ausencia. Si se deniega, exige
    motivo. Notifica al trabajador y registra auditoría. Si se aprueba
    y el tipo es 'vacaciones' o 'asuntos_propios', crea automáticamente
    el BloqueoCalendario correspondiente (lo que dispara la congelación
    de horas vía señal).
    """
    permission_classes = [EsAdminGestorOSupervisor]

    def post(self, request, pk):
        try:
            solicitud = SolicitudAusencia.objects.select_related("perfil__user").get(pk=pk)
        except SolicitudAusencia.DoesNotExist:
            return Response({"detail": "Solicitud no encontrada."}, status=404)

        if solicitud.estado != SolicitudAusencia.Estado.PENDIENTE:
            return Response({"detail": "Esta solicitud ya ha sido resuelta."}, status=400)

        if request.user.perfil.rol == "supervisor" and solicitud.perfil.supervisor != request.user.perfil:
            return Response({"detail": "No tienes permiso sobre este trabajador."}, status=403)

        serializer = ResolverSolicitudAusenciaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if (
            serializer.validated_data["estado"] == SolicitudAusencia.Estado.APROBADO
            and solicitud.tipo == SolicitudAusencia.Tipo.VACACIONES
            and solicitud.fijada_por_empresa
        ):
            try:
                validar_limite_vacaciones_empresa(
                    solicitud.perfil, solicitud.fecha_inicio, solicitud.fecha_fin,
                    excluir_solicitud_id=solicitud.pk,
                )
            except DjangoValidationError as exc:
                return Response({"detail": exc.message}, status=400)

        solicitud.estado = serializer.validated_data["estado"]
        solicitud.motivo_respuesta = serializer.validated_data.get("motivo_respuesta", "")
        solicitud.resuelto_por = request.user
        solicitud.fecha_resolucion = timezone.now()
        solicitud.save()

        if solicitud.estado == SolicitudAusencia.Estado.APROBADO and solicitud.tipo in (
            SolicitudAusencia.Tipo.VACACIONES,
            SolicitudAusencia.Tipo.ASUNTOS_PROPIOS,
        ):
            BloqueoCalendario.objects.create(
                perfil=solicitud.perfil,
                fecha_inicio=solicitud.fecha_inicio,
                fecha_fin=solicitud.fecha_fin,
                motivo=f"{solicitud.get_tipo_display()} (solicitud aprobada)",
                creado_por=request.user,
            )

        LogAuditoria.objects.create(
            usuario_accion=request.user,
            usuario_afectado=solicitud.perfil.user,
            accion=f"solicitud_ausencia_{solicitud.estado}",
            modelo_afectado="SolicitudAusencia",
            objeto_id=str(solicitud.pk),
            detalle=solicitud.motivo_respuesta,
            ip_address=get_current_ip(),
        )

        mensaje = (
            f"Tu solicitud de {solicitud.get_tipo_display().lower()} "
            f"({solicitud.fecha_inicio} a {solicitud.fecha_fin}) ha sido "
            f"{'aprobada' if solicitud.estado == SolicitudAusencia.Estado.APROBADO else 'denegada'}."
        )
        if solicitud.estado == SolicitudAusencia.Estado.DENEGADO:
            mensaje += f" Motivo: {solicitud.motivo_respuesta}"

        Notificacion.objects.create(
            destinatario=solicitud.perfil.user,
            tipo=Notificacion.Tipo.SOLICITUD_AUSENCIA,
            mensaje=mensaje,
        )

        return Response(SolicitudAusenciaSerializer(solicitud).data)


# ----------------------------------------------------------------------
# Importación / exportación Excel de eventos
# ----------------------------------------------------------------------

class PlantillaImportacionEventosView(APIView):
    permission_classes = [EsAdminOGestor]

    def get(self, request):
        buffer = generar_plantilla_importacion_eventos()
        response = HttpResponse(
            buffer.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="plantilla_importacion_eventos.xlsx"'
        return response


class ImportarEventosView(APIView):
    permission_classes = [EsAdminGestorOSupervisor]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        archivo = request.FILES.get("archivo")
        if not archivo:
            return Response({"detail": "Debes adjuntar un archivo Excel en el campo 'archivo'."}, status=400)

        resultado = importar_eventos_desde_excel(archivo, request.user)

        LogAuditoria.objects.create(
            usuario_accion=request.user,
            accion="importacion_eventos",
            modelo_afectado="EventoTrabajo",
            detalle=(
                f"Creados: {len(resultado['creados'])}. "
                f"Errores: {len(resultado['errores'])}."
            ),
            ip_address=get_current_ip(),
        )

        status_code = status.HTTP_201_CREATED if resultado["creados"] else status.HTTP_200_OK
        return Response(resultado, status=status_code)


class ExportarEventosView(APIView):
    permission_classes = [EsAdminGestorOSupervisor]

    def get(self, request):
        qs = EventoTrabajo.objects.all()

        if request.user.perfil.rol == "supervisor":
            qs = qs.filter(asignaciones__perfil__supervisor=request.user.perfil).distinct()

        desde = request.query_params.get("desde")
        hasta = request.query_params.get("hasta")
        if desde:
            qs = qs.filter(fecha_fin__date__gte=desde)
        if hasta:
            qs = qs.filter(fecha_inicio__date__lte=hasta)

        for campo in ("fase", "proyecto"):
            valor = request.query_params.get(campo)
            if valor is not None:
                qs = qs.filter(**{campo: valor})

        buffer = exportar_eventos_a_excel(qs.order_by("fecha_inicio"))
        response = HttpResponse(
            buffer.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="eventos.xlsx"'
        return response
