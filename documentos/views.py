from rest_framework import generics, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.middleware import get_current_ip
from core.models import LogAuditoria
from core.permissions import EsAdminGestorOSupervisor, EsAdminOGestor

from .models import AsignacionVehiculo, Documento, Vehiculo
from .serializers import (
    AsignacionVehiculoSerializer,
    DocumentoMinimoSerializer,
    DocumentoSerializer,
    ValidarDocumentoSerializer,
    VehiculoSerializer,
)


class DocumentoViewSet(viewsets.ModelViewSet):
    """
    Subida y consulta de documentos adjuntos (hojas de ruta, vehículos,
    estancia, tickets, material).

    - Admin/gestor_rrhh/supervisor: ven y gestionan todos los documentos.
    - Trabajadores internos: ven y suben los suyos y los de sus eventos
      asignados.
    - Trabajadores externos: vista mínima, solo lo suyo y lo de sus
      eventos.
    """
    serializer_class = DocumentoSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["tipo", "estado_validacion", "evento_asociado", "usuario_asociado"]

    def get_serializer_class(self):
        if self.request.user.perfil.es_externo:
            return DocumentoMinimoSerializer
        return DocumentoSerializer

    def get_queryset(self):
        perfil = self.request.user.perfil
        qs = Documento.objects.select_related("evento_asociado", "usuario_asociado", "subido_por")

        if perfil.rol in ("admin", "gestor_rrhh"):
            return qs.all()

        from calendario.models import AsignacionEvento
        eventos_ids = AsignacionEvento.objects.filter(perfil=perfil).values_list(
            "evento_id", flat=True
        )

        if perfil.rol == "supervisor":
            from django.db.models import Q
            equipo_ids = perfil.subordinados.values_list("id", flat=True)
            return qs.filter(
                Q(usuario_asociado=perfil)
                | Q(usuario_asociado_id__in=equipo_ids)
                | Q(evento_asociado_id__in=eventos_ids)
            )

        from django.db.models import Q
        return qs.filter(Q(usuario_asociado=perfil) | Q(evento_asociado_id__in=eventos_ids))

    def perform_create(self, serializer):
        serializer.save(subido_por=self.request.user)


class ValidarDocumentoView(APIView):
    """
    Marca un documento (típicamente un ticket de gasto) como validado o
    rechazado por administración, con notas opcionales.
    """
    permission_classes = [EsAdminGestorOSupervisor]

    def post(self, request, pk):
        try:
            documento = Documento.objects.get(pk=pk)
        except Documento.DoesNotExist:
            return Response({"detail": "Documento no encontrado."}, status=404)

        serializer = ValidarDocumentoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        documento.estado_validacion = serializer.validated_data["estado_validacion"]
        documento.notas = serializer.validated_data.get("notas", documento.notas)
        documento.save()

        LogAuditoria.objects.create(
            usuario_accion=request.user,
            usuario_afectado=documento.usuario_asociado.user if documento.usuario_asociado else None,
            accion=f"documento_{documento.estado_validacion}",
            modelo_afectado="Documento",
            objeto_id=str(documento.pk),
            ip_address=get_current_ip(),
        )

        return Response(DocumentoSerializer(documento).data)


class VehiculoViewSet(viewsets.ModelViewSet):
    queryset = Vehiculo.objects.all()
    serializer_class = VehiculoSerializer
    permission_classes = [EsAdminOGestor]
    filterset_fields = ["activo"]


class AsignacionVehiculoViewSet(viewsets.ModelViewSet):
    """
    Gestión de asignaciones de vehículo. Admin/gestor_rrhh ven todas;
    los trabajadores (incluidos externos) ven solo las suyas.
    """
    serializer_class = AsignacionVehiculoSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["vehiculo", "perfil", "evento"]

    def get_queryset(self):
        qs = AsignacionVehiculo.objects.select_related("vehiculo", "perfil", "evento")
        perfil = self.request.user.perfil
        if perfil.rol in ("admin", "gestor_rrhh"):
            return qs.all()
        return qs.filter(perfil=perfil)

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [EsAdminOGestor()]
        return [IsAuthenticated()]


class MisDocumentosView(generics.ListCreateAPIView):
    """
    Acceso directo y simplificado a "mis documentos" (sin necesidad de
    filtrar manualmente por usuario_asociado en el viewset general).
    Útil para la pantalla "adjuntar tickets/material" del trabajador.
    """
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.request.user.perfil.es_externo:
            return DocumentoMinimoSerializer
        return DocumentoSerializer

    def get_queryset(self):
        return Documento.objects.filter(usuario_asociado=self.request.user.perfil)

    def perform_create(self, serializer):
        serializer.save(
            subido_por=self.request.user,
            usuario_asociado=self.request.user.perfil,
        )
