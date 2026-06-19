from django.http import HttpResponse
from django.utils import timezone
from rest_framework import generics, status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import EsAdminGestorOSupervisor, EsAdminOGestor

from .importacion_exportacion import exportar_resumen_horas_a_excel
from .models import CategoriaConvenio, ConfiguracionAnual, ConvenioColectivo, DiaFestivo, ResumenHorasAnual
from .serializers import (
    CategoriaConvenioSerializer,
    CompletarWizardSerializer,
    ConfiguracionAnualSerializer,
    ConfirmarConvenioWizardSerializer,
    ConvenioColectivoSerializer,
    DiaFestivoSerializer,
    EstadoWizardSerializer,
    GuardarFestivosWizardSerializer,
    ResumenHorasAnualSerializer,
)
from .wizard import (
    completar_wizard,
    confirmar_convenio_para_anio,
    guardar_festivos_anio,
    obtener_estado_wizard,
)


class ConvenioColectivoViewSet(viewsets.ModelViewSet):
    queryset = ConvenioColectivo.objects.prefetch_related("categorias").all()
    serializer_class = ConvenioColectivoSerializer
    permission_classes = [EsAdminOGestor]
    filterset_fields = ["activo", "anio_vigencia"]


class CategoriaConvenioViewSet(viewsets.ModelViewSet):
    queryset = CategoriaConvenio.objects.select_related("convenio").all()
    serializer_class = CategoriaConvenioSerializer
    permission_classes = [EsAdminOGestor]
    filterset_fields = ["convenio"]


class ResumenHorasAnualViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Consulta de resúmenes de horas anuales (calculados periódicamente
    por Celery). Admin/gestor_rrhh/supervisor ven todos (supervisor solo
    su equipo); cada trabajador ve los suyos vía MisHorasView.
    """
    queryset = ResumenHorasAnual.objects.select_related("perfil", "perfil__user").all()
    serializer_class = ResumenHorasAnualSerializer
    permission_classes = [EsAdminGestorOSupervisor]
    filterset_fields = ["perfil", "anio"]

    def get_queryset(self):
        qs = super().get_queryset()
        perfil = self.request.user.perfil
        if perfil.rol == "supervisor":
            return qs.filter(perfil__supervisor=perfil)
        return qs


class MisHorasView(generics.ListAPIView):
    """
    Permite a cualquier trabajador (interno o externo) consultar su
    propio historial de horas anuales, incluyendo las horas de más
    sobre el convenio.
    """
    serializer_class = ResumenHorasAnualSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return ResumenHorasAnual.objects.filter(perfil=self.request.user.perfil)


class ExportarResumenHorasView(APIView):
    """
    Exporta el resumen anual de horas a Excel. Admite filtro por año
    (?anio=2026) y, para supervisores, se limita a su equipo.
    """
    permission_classes = [EsAdminGestorOSupervisor]

    def get(self, request):
        qs = ResumenHorasAnual.objects.all()

        if request.user.perfil.rol == "supervisor":
            qs = qs.filter(perfil__supervisor=request.user.perfil)

        anio = request.query_params.get("anio")
        if anio:
            qs = qs.filter(anio=anio)

        buffer = exportar_resumen_horas_a_excel(qs.order_by("perfil__apellidos", "anio"))
        response = HttpResponse(
            buffer.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="resumen_horas.xlsx"'
        return response


class DiaFestivoViewSet(viewsets.ModelViewSet):
    """
    Días festivos de empresa por año. Pensado tanto para edición
    directa como para ser sustituidos en bloque vía el paso 2 del
    wizard anual.
    """
    queryset = DiaFestivo.objects.all()
    serializer_class = DiaFestivoSerializer
    permission_classes = [EsAdminOGestor]
    filterset_fields = ["tipo"]

    def get_queryset(self):
        qs = super().get_queryset()
        anio = self.request.query_params.get("anio")
        if anio:
            qs = qs.filter(fecha__year=anio)
        return qs


class ConfiguracionAnualViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Histórico de configuraciones anuales (qué convenio se confirmó
    cada año y si el wizard se completó). Solo lectura: la edición se
    hace siempre a través de los endpoints del wizard.
    """
    queryset = ConfiguracionAnual.objects.select_related("convenio", "completado_por").all()
    serializer_class = ConfiguracionAnualSerializer
    permission_classes = [EsAdminOGestor]
    filterset_fields = ["anio", "completado"]


class EstadoWizardView(APIView):
    """
    Indica si el wizard de configuración inicial/anual debe mostrarse
    (primera vez que se usa el sistema, o año nuevo sin configurar
    todavía) y el progreso actual.

    GET /api/convenios/wizard/estado/?anio=2026 (anio opcional, por defecto el actual)
    """
    permission_classes = [EsAdminOGestor]

    def get(self, request):
        anio = request.query_params.get("anio")
        estado = obtener_estado_wizard(int(anio) if anio else None)
        return Response(EstadoWizardSerializer(estado).data)


class ConfirmarConvenioWizardView(APIView):
    """
    Paso 1 del wizard: confirma (o cambia) el convenio aplicable para
    el año. Si el convenio elegido no es el actualmente activo, lo
    activa y desactiva el resto.
    """
    permission_classes = [EsAdminOGestor]

    def post(self, request):
        serializer = ConfirmarConvenioWizardSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data

        anio = datos.get("anio") or timezone.now().year
        configuracion = confirmar_convenio_para_anio(anio, datos["convenio"], request.user)

        return Response(ConfiguracionAnualSerializer(configuracion).data, status=status.HTTP_200_OK)


class GuardarFestivosWizardView(APIView):
    """
    Paso 2 del wizard: sustituye en bloque los festivos de empresa del
    año por la lista indicada.
    """
    permission_classes = [EsAdminOGestor]

    def post(self, request):
        serializer = GuardarFestivosWizardSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data

        anio = datos.get("anio") or timezone.now().year
        festivos = guardar_festivos_anio(anio, datos["festivos"], request.user)

        return Response(DiaFestivoSerializer(festivos, many=True).data, status=status.HTTP_200_OK)


class CompletarWizardView(APIView):
    """
    Marca el wizard del año como completado. Requiere que el paso 1
    (convenio confirmado) ya se haya realizado.
    """
    permission_classes = [EsAdminOGestor]

    def post(self, request):
        serializer = CompletarWizardSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data

        anio = datos.get("anio") or timezone.now().year
        try:
            configuracion = completar_wizard(anio, request.user)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)

        return Response(ConfiguracionAnualSerializer(configuracion).data, status=status.HTTP_200_OK)
