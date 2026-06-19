from django.http import HttpResponse
from rest_framework import status, viewsets
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from calendario.models import EventoTrabajo
from core.middleware import get_current_ip
from core.models import LogAuditoria
from core.permissions import EsAdminGestorOSupervisor, EsAdminOGestor

from .disponibilidad import comprobar_disponibilidad_y_sugerir, registrar_uso_proveedor
from .importacion_exportacion import (
    exportar_material_a_csv,
    generar_plantilla_csv_material,
    importar_material_desde_csv,
)
from .models import AsignacionMaterial, CategoriaMaterial, Material, ProveedorAlquiler, ProveedorHabitualMaterial
from .serializers import (
    AsignacionMaterialSerializer,
    AsignarMaterialSerializer,
    CategoriaMaterialSerializer,
    MaterialSerializer,
    ProveedorAlquilerSerializer,
    ProveedorHabitualMaterialSerializer,
)


class CategoriaMaterialViewSet(viewsets.ModelViewSet):
    queryset = CategoriaMaterial.objects.all()
    serializer_class = CategoriaMaterialSerializer
    permission_classes = [EsAdminGestorOSupervisor]


class MaterialViewSet(viewsets.ModelViewSet):
    """
    Inventario propio de material. Soporta CRUD completo (alta, edición,
    borrado) desde el panel de administración, además de la importación
    masiva por CSV/Excel.
    """
    queryset = Material.objects.select_related("categoria").all()
    serializer_class = MaterialSerializer
    permission_classes = [EsAdminGestorOSupervisor]
    filterset_fields = ["categoria", "activo", "favorito"]

    def destroy(self, request, *args, **kwargs):
        """
        Si el material ya tiene asignaciones históricas a eventos, no
        se borra físicamente (perdería trazabilidad de qué se usó en
        eventos pasados): se desactiva en su lugar.
        """
        instance = self.get_object()
        if instance.asignaciones_evento.exists():
            instance.activo = False
            instance.save(update_fields=["activo"])
            return Response(
                {"detail": "El material tiene historial de uso en eventos: se ha desactivado en lugar de borrarse."},
                status=status.HTTP_200_OK,
            )
        return super().destroy(request, *args, **kwargs)


class PlantillaImportacionMaterialView(APIView):
    """
    Descarga una plantilla CSV vacía (solo cabeceras), para empezar un
    inventario desde cero con el formato correcto.
    """
    permission_classes = [EsAdminOGestor]

    def get(self, request):
        buffer = generar_plantilla_csv_material()
        response = HttpResponse(buffer.read(), content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="plantilla_material.csv"'
        return response


class ImportarMaterialView(APIView):
    """
    Importa material desde CSV o Excel. El parámetro `modo` decide si
    se reemplaza el inventario completo (desactivando lo que no
    aparezca en el archivo) o solo se añade/actualiza sin tocar el
    resto.

    Body: multipart/form-data con 'archivo' y opcionalmente 'modo'
    ('actualizar' por defecto, o 'reemplazar').
    """
    permission_classes = [EsAdminOGestor]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        archivo = request.FILES.get("archivo")
        if not archivo:
            return Response({"detail": "Debes adjuntar un archivo CSV o Excel en el campo 'archivo'."}, status=400)

        modo = request.data.get("modo", "actualizar")
        if modo not in ("actualizar", "reemplazar"):
            return Response({"detail": "El parámetro 'modo' debe ser 'actualizar' o 'reemplazar'."}, status=400)

        resultado = importar_material_desde_csv(archivo, modo=modo)

        LogAuditoria.objects.create(
            usuario_accion=request.user,
            accion=f"importacion_material_{modo}",
            modelo_afectado="Material",
            detalle=(
                f"Creados: {len(resultado['creados'])}. "
                f"Actualizados: {len(resultado['actualizados'])}. "
                f"Desactivados: {len(resultado['desactivados'])}. "
                f"Errores: {len(resultado['errores'])}."
            ),
            ip_address=get_current_ip(),
        )

        status_code = status.HTTP_201_CREATED if (resultado["creados"] or resultado["actualizados"]) else status.HTTP_200_OK
        return Response(resultado, status=status_code)


class ExportarMaterialView(APIView):
    permission_classes = [EsAdminGestorOSupervisor]

    def get(self, request):
        qs = Material.objects.select_related("categoria").all()
        if request.query_params.get("solo_activos") == "1":
            qs = qs.filter(activo=True)

        buffer = exportar_material_a_csv(qs.order_by("nombre"))
        response = HttpResponse(buffer.read(), content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="material.csv"'
        return response


class ProveedorAlquilerViewSet(viewsets.ModelViewSet):
    queryset = ProveedorAlquiler.objects.all()
    serializer_class = ProveedorAlquilerSerializer
    permission_classes = [EsAdminGestorOSupervisor]
    filterset_fields = ["activo"]


class ProveedorHabitualMaterialViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Histórico de qué proveedor se ha usado habitualmente para cada
    material, usado para recordar de dónde se alquiló la última vez.
    """
    queryset = ProveedorHabitualMaterial.objects.select_related("material", "proveedor").all()
    serializer_class = ProveedorHabitualMaterialSerializer
    permission_classes = [EsAdminGestorOSupervisor]
    filterset_fields = ["material", "proveedor"]


class MaterialDeEventoViewSet(viewsets.ModelViewSet):
    """
    CRUD directo de AsignacionMaterial. Para la asignación habitual
    con comprobación de disponibilidad, usar AsignarMaterialEventoView.
    """
    queryset = AsignacionMaterial.objects.select_related("material", "evento", "proveedor_alquiler").all()
    serializer_class = AsignacionMaterialSerializer
    permission_classes = [EsAdminGestorOSupervisor]
    filterset_fields = ["evento", "material", "cubierto_con_alquiler"]

    def perform_create(self, serializer):
        serializer.save(creado_por=self.request.user)


class AsignarMaterialEventoView(APIView):
    """
    Asigna material a un evento comprobando primero la disponibilidad
    real de stock propio para esas fechas. Si no hay suficiente:

      - Si `confirmar_con_alquiler=False`: NO crea la asignación, y
        devuelve el déficit junto con el proveedor de alquiler
        sugerido (el más reciente usado para ese material), para que
        el frontend pueda mostrarlo y pedir confirmación.
      - Si `confirmar_con_alquiler=True`: crea la asignación marcada
        como cubierta con alquiler, usando el proveedor indicado (o el
        sugerido si no se especifica otro), y registra ese proveedor
        como habitual para ese material de cara a futuras ocasiones.
    """
    permission_classes = [EsAdminGestorOSupervisor]

    def post(self, request, evento_id):
        try:
            evento = EventoTrabajo.objects.get(pk=evento_id)
        except EventoTrabajo.DoesNotExist:
            return Response({"detail": "Evento no encontrado."}, status=404)

        serializer = AsignarMaterialSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data

        material = datos["material"]
        cantidad = datos["cantidad"]

        chequeo = comprobar_disponibilidad_y_sugerir(
            material, cantidad, evento.fecha_inicio, evento.fecha_fin
        )

        if not chequeo["disponible"] and not datos.get("confirmar_con_alquiler"):
            return Response({
                "requiere_confirmacion": True,
                "disponible": False,
                "cantidad_disponible": chequeo["cantidad_disponible"],
                "deficit": chequeo["deficit"],
                "proveedor_sugerido": (
                    ProveedorHabitualMaterialSerializer(chequeo["proveedor_sugerido"]).data
                    if chequeo["proveedor_sugerido"] else None
                ),
                "detail": (
                    f"Solo hay {chequeo['cantidad_disponible']} {material.unidad_medida} disponibles de "
                    f"'{material.nombre}' para estas fechas (faltan {chequeo['deficit']}). "
                    "Confirma para asignarlo igualmente marcándolo como alquilado."
                ),
            }, status=200)

        cubierto_con_alquiler = not chequeo["disponible"]
        proveedor = datos.get("proveedor_alquiler") or (
            chequeo["proveedor_sugerido"].proveedor if chequeo["proveedor_sugerido"] else None
        )

        if cubierto_con_alquiler and not proveedor:
            return Response(
                {"detail": "No hay stock suficiente y no se ha indicado ni hay un proveedor de alquiler sugerido."},
                status=400,
            )

        asignacion = AsignacionMaterial(
            evento=evento,
            material=material,
            cantidad=cantidad,
            cubierto_con_alquiler=cubierto_con_alquiler,
            proveedor_alquiler=proveedor if cubierto_con_alquiler else None,
            coste_alquiler=datos.get("coste_alquiler") if cubierto_con_alquiler else None,
            notas=datos.get("notas", ""),
            creado_por=request.user,
        )
        asignacion.full_clean()
        asignacion.save()

        if cubierto_con_alquiler and proveedor:
            registrar_uso_proveedor(
                material, proveedor,
                precio_alquiler_referencia=datos.get("coste_alquiler"),
                notas=f"Usado para el evento '{evento.titulo}'",
            )

        return Response(AsignacionMaterialSerializer(asignacion).data, status=status.HTTP_201_CREATED)
