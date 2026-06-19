from django.http import HttpResponse
from django.utils import timezone
from rest_framework import generics, status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.middleware import get_current_ip
from core.models import LogAuditoria
from core.permissions import EsAdminGestorOSupervisor, EsAdminOGestor

from .importacion_exportacion import exportar_fichajes_a_excel
from .models import Fichaje
from .serializers import CrearFichajeSerializer, EditarFichajeSerializer, FichajeSerializer
from .utils import fichaje_dentro_de_geozona


class RegistrarFichajeView(generics.CreateAPIView):
    """
    Endpoint principal para que un trabajador registre su propio
    fichaje (entrada/salida/pausas) desde web o app móvil, incluyendo
    geolocalización capturada en el momento.
    """
    serializer_class = CrearFichajeSerializer
    permission_classes = [IsAuthenticated]

    def create(self, request, *args, **kwargs):
        perfil = request.user.perfil

        if perfil.bloqueado:
            return Response(
                {"detail": "Tu cuenta está bloqueada. Contacta con administración."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        evento = serializer.validated_data.get("evento_asociado")
        lat = serializer.validated_data.get("latitud")
        lng = serializer.validated_data.get("longitud")

        valido = True
        if evento and evento.geozona:
            valido = fichaje_dentro_de_geozona(lat, lng, evento.geozona)

        fichaje = serializer.save(
            perfil=perfil,
            ip_address=get_current_ip(),
            valido=valido,
            timestamp=serializer.validated_data.get("timestamp") or timezone.now(),
        )

        return Response(FichajeSerializer(fichaje).data, status=status.HTTP_201_CREATED)


class MisFichajesView(generics.ListAPIView):
    """
    Listado de fichajes propios, con filtros por rango de fechas vía
    query params (?desde=YYYY-MM-DD&hasta=YYYY-MM-DD).
    """
    serializer_class = FichajeSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = Fichaje.objects.filter(perfil=self.request.user.perfil)
        desde = self.request.query_params.get("desde")
        hasta = self.request.query_params.get("hasta")
        if desde:
            qs = qs.filter(timestamp__date__gte=desde)
        if hasta:
            qs = qs.filter(timestamp__date__lte=hasta)
        return qs


class FichajeAdminViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Vista administrativa de todos los fichajes, filtrable por perfil,
    rango de fechas y validez de geozona. Solo lectura: las correcciones
    se hacen mediante EditarFichajeView para garantizar trazabilidad.
    """
    queryset = Fichaje.objects.select_related("perfil", "perfil__user").all()
    serializer_class = FichajeSerializer
    permission_classes = [EsAdminGestorOSupervisor]
    filterset_fields = ["perfil", "tipo", "valido", "dispositivo"]

    def get_queryset(self):
        qs = super().get_queryset()
        perfil = self.request.user.perfil
        if perfil.rol == "supervisor":
            qs = qs.filter(perfil__supervisor=perfil)

        desde = self.request.query_params.get("desde")
        hasta = self.request.query_params.get("hasta")
        if desde:
            qs = qs.filter(timestamp__date__gte=desde)
        if hasta:
            qs = qs.filter(timestamp__date__lte=hasta)
        return qs


class EditarFichajeView(APIView):
    """
    Corrección administrativa de un fichaje existente. Exige motivo y
    registra el cambio en el log de auditoría, marcando el fichaje
    como editado manualmente.
    """
    permission_classes = [EsAdminOGestor]

    def patch(self, request, pk):
        try:
            fichaje = Fichaje.objects.get(pk=pk)
        except Fichaje.DoesNotExist:
            return Response({"detail": "Fichaje no encontrado."}, status=404)

        serializer = EditarFichajeSerializer(fichaje, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        valores_anteriores = {
            "tipo": fichaje.tipo,
            "timestamp": fichaje.timestamp.isoformat(),
        }

        fichaje = serializer.save(editado_manualmente=True, editado_por=request.user)

        LogAuditoria.objects.create(
            usuario_accion=request.user,
            usuario_afectado=fichaje.perfil.user,
            accion="edicion_fichaje",
            modelo_afectado="Fichaje",
            objeto_id=str(fichaje.pk),
            detalle=(
                f"Motivo: {serializer.validated_data.get('motivo_edicion')}. "
                f"Valores anteriores: {valores_anteriores}"
            ),
            ip_address=get_current_ip(),
        )

        return Response(FichajeSerializer(fichaje).data)


class ExportarFichajesView(APIView):
    """
    Exporta fichajes a Excel. Admite filtros por perfil, rango de
    fechas (?desde=YYYY-MM-DD&hasta=YYYY-MM-DD), tipo y validez de
    geozona. Pensado para entrega a asesoría laboral o revisión interna.
    """
    permission_classes = [EsAdminGestorOSupervisor]

    def get(self, request):
        qs = Fichaje.objects.all()

        if request.user.perfil.rol == "supervisor":
            qs = qs.filter(perfil__supervisor=request.user.perfil)

        desde = request.query_params.get("desde")
        hasta = request.query_params.get("hasta")
        if desde:
            qs = qs.filter(timestamp__date__gte=desde)
        if hasta:
            qs = qs.filter(timestamp__date__lte=hasta)

        for campo in ("perfil", "tipo", "valido"):
            valor = request.query_params.get(campo)
            if valor is not None:
                qs = qs.filter(**{campo: valor})

        buffer = exportar_fichajes_a_excel(qs.order_by("timestamp"))
        response = HttpResponse(
            buffer.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="fichajes.xlsx"'
        return response
