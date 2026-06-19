from django.shortcuts import get_object_or_404
from rest_framework import generics, status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.middleware import get_current_ip
from core.models import Notificacion
from core.permissions import EsAdminGestorOSupervisor

from .gestion_pactos import (
    confirmar_pacto_desde_app,
    confirmar_pacto_via_enlace_publico,
    crear_nuevo_pacto,
    obtener_pacto_vigente,
)
from .models import ConsentimientoPactoExterno, FichajeManualExterno, PactoJornadaExterno
from .serializers_pactos import (
    AceptarConsentimientoPublicoSerializer,
    ConsentimientoPactoExternoPublicoSerializer,
    CrearPactoJornadaExternoSerializer,
    FichajeManualExternoSerializer,
    PactoJornadaExternoSerializer,
)


class PactoJornadaExternoViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Histórico de pactos de jornada de trabajadores externos. Solo
    lectura: la creación de un pacto nuevo se hace siempre vía
    CrearPactoJornadaExternoView (nunca editando uno existente, para
    no perder el histórico de "cómo se pactó la vez anterior").

    Administración ve todos; el propio trabajador externo solo ve los
    suyos (como recordatorio de lo pactado).
    """
    serializer_class = PactoJornadaExternoSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["perfil", "evento", "confirmado_administracion", "confirmado_trabajador"]

    def get_queryset(self):
        perfil = self.request.user.perfil
        qs = PactoJornadaExterno.objects.select_related("perfil", "evento")
        if perfil.rol in ("admin", "gestor_rrhh", "supervisor"):
            return qs.all()
        return qs.filter(perfil=perfil)


class CrearPactoJornadaExternoView(APIView):
    """
    Administración (o el encargado del evento, vía permiso de
    supervisor) registra un nuevo pacto de jornada con un trabajador
    externo. Genera automáticamente el enlace público de
    consentimiento salvo que se indique lo contrario, y notifica al
    trabajador si tiene cuenta en el sistema.
    """
    permission_classes = [EsAdminGestorOSupervisor]

    def post(self, request):
        serializer = CrearPactoJornadaExternoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data

        pacto = crear_nuevo_pacto(
            perfil=datos["perfil"],
            usuario_administracion=request.user,
            tipo_calculo=datos["tipo_calculo"],
            numero_jornadas=datos.get("numero_jornadas"),
            horas_pactadas=datos.get("horas_pactadas"),
            notas=datos.get("notas", ""),
            evento=datos.get("evento"),
            generar_enlace_consentimiento=datos.get("generar_enlace_consentimiento", True),
        )

        Notificacion.objects.create(
            destinatario=pacto.perfil.user,
            tipo=Notificacion.Tipo.PACTO_JORNADA,
            mensaje=(
                f"Se ha registrado un nuevo acuerdo de jornada contigo "
                f"({pacto.resumen_corto}). Revísalo y confírmalo."
            ),
        )

        respuesta = PactoJornadaExternoSerializer(pacto).data
        consentimiento = getattr(pacto, "consentimiento_enlace", None)
        if consentimiento:
            respuesta["enlace_consentimiento_token"] = str(consentimiento.token)

        return Response(respuesta, status=status.HTTP_201_CREATED)


class ConfirmarPactoDesdeAppView(APIView):
    """
    El propio trabajador externo, si usa la aplicación, confirma desde
    aquí un pacto pendiente.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        pacto = get_object_or_404(PactoJornadaExterno, pk=pk)
        try:
            confirmar_pacto_desde_app(pacto, request.user.perfil)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=403)
        return Response(PactoJornadaExternoSerializer(pacto).data)


class PactoVigenteView(generics.RetrieveAPIView):
    """
    Devuelve el pacto vigente (recordatorio de cómo se pactó la última
    vez) para un perfil, opcionalmente acotado a un evento concreto.
    GET /api/usuarios/pactos/vigente/?perfil=<id>&evento=<id opcional>
    """
    serializer_class = PactoJornadaExternoSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        perfil_id = self.request.query_params.get("perfil")
        evento_id = self.request.query_params.get("evento")

        perfil_solicitante = self.request.user.perfil
        if perfil_solicitante.rol not in ("admin", "gestor_rrhh", "supervisor"):
            # Un trabajador externo solo puede consultar su propio pacto
            perfil_id = str(perfil_solicitante.id)

        from .models import PerfilUsuario
        perfil = get_object_or_404(PerfilUsuario, pk=perfil_id)

        evento = None
        if evento_id:
            from calendario.models import EventoTrabajo
            evento = get_object_or_404(EventoTrabajo, pk=evento_id)

        pacto = obtener_pacto_vigente(perfil, evento)
        if pacto is None:
            from rest_framework.exceptions import NotFound
            raise NotFound("No hay ningún pacto de jornada registrado para este trabajador todavía.")
        return pacto


# ----------------------------------------------------------------------
# Enlace público de consentimiento (sin autenticación)
# ----------------------------------------------------------------------

class ConsentimientoPactoPublicoView(APIView):
    """
    Vista pública (sin login) a la que accede el trabajador externo
    mediante el enlace enviado por administración (p.ej. por WhatsApp o
    email), identificada por un token UUID impredecible.

    GET  /api/usuarios/consentimiento-publico/<token>/  -> ver el acuerdo
    POST /api/usuarios/consentimiento-publico/<token>/  -> aceptar, indicando su DNI/NIE
    """
    permission_classes = []
    authentication_classes = []

    def get(self, request, token):
        consentimiento = get_object_or_404(ConsentimientoPactoExterno, token=token)
        return Response(ConsentimientoPactoExternoPublicoSerializer(consentimiento).data)

    def post(self, request, token):
        consentimiento = get_object_or_404(ConsentimientoPactoExterno, token=token)

        serializer = AceptarConsentimientoPublicoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ok, mensaje = confirmar_pacto_via_enlace_publico(
            consentimiento,
            serializer.validated_data["dni_nie"],
            get_current_ip(),
        )

        if not ok:
            return Response({"detail": mensaje}, status=400)

        return Response({"detail": mensaje})


# ----------------------------------------------------------------------
# Fichaje manual de externos
# ----------------------------------------------------------------------

class FichajeManualExternoViewSet(viewsets.ModelViewSet):
    """
    Permite a administración o al encargado/jefe técnico de un evento
    registrar manualmente las horas/jornadas de un trabajador externo
    que no usa la aplicación de fichaje.
    """
    serializer_class = FichajeManualExternoSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["perfil", "evento", "tipo_registro"]

    def get_queryset(self):
        perfil = self.request.user.perfil
        qs = FichajeManualExterno.objects.select_related("perfil", "evento")

        if perfil.rol in ("admin", "gestor_rrhh"):
            return qs.all()

        # Un encargado de evento puede ver/crear fichajes manuales de
        # los eventos que tiene a su cargo.
        return qs.filter(evento__encargado=perfil)

    def perform_create(self, serializer):
        perfil = self.request.user.perfil
        evento = serializer.validated_data["evento"]

        es_encargado = evento.encargado_id == perfil.id
        es_admin = perfil.rol in ("admin", "gestor_rrhh")
        if not (es_encargado or es_admin):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied(
                "Solo el encargado del evento o administración pueden registrar fichajes manuales."
            )

        serializer.save(registrado_por=self.request.user)
