from rest_framework import serializers

from .models import AsignacionVehiculo, Documento, Vehiculo


class DocumentoSerializer(serializers.ModelSerializer):
    subido_por_nombre = serializers.SerializerMethodField()
    usuario_asociado_nombre = serializers.SerializerMethodField()
    evento_titulo = serializers.CharField(source="evento_asociado.titulo", read_only=True, default=None)

    class Meta:
        model = Documento
        fields = [
            "id", "titulo", "tipo", "archivo",
            "evento_asociado", "evento_titulo",
            "usuario_asociado", "usuario_asociado_nombre",
            "importe", "estado_validacion", "notas",
            "subido_por", "subido_por_nombre", "fecha_subida",
        ]
        read_only_fields = ["subido_por", "fecha_subida", "estado_validacion"]

    def get_subido_por_nombre(self, obj):
        return str(obj.subido_por) if obj.subido_por else None

    def get_usuario_asociado_nombre(self, obj):
        return str(obj.usuario_asociado) if obj.usuario_asociado else None


class DocumentoMinimoSerializer(serializers.ModelSerializer):
    """
    Vista reducida para trabajadores externos: solo lo necesario para
    consultar/descargar sus propios documentos o los de su evento.
    """

    class Meta:
        model = Documento
        fields = ["id", "titulo", "tipo", "archivo", "evento_asociado", "fecha_subida"]


class ValidarDocumentoSerializer(serializers.Serializer):
    estado_validacion = serializers.ChoiceField(choices=Documento.EstadoValidacion.choices)
    notas = serializers.CharField(required=False, allow_blank=True)


class VehiculoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vehiculo
        fields = [
            "id", "matricula", "marca", "modelo",
            "itv_caducidad", "seguro_caducidad", "activo",
        ]


class AsignacionVehiculoSerializer(serializers.ModelSerializer):
    perfil_nombre = serializers.SerializerMethodField()
    vehiculo_matricula = serializers.CharField(source="vehiculo.matricula", read_only=True)

    class Meta:
        model = AsignacionVehiculo
        fields = [
            "id", "vehiculo", "vehiculo_matricula", "perfil", "perfil_nombre",
            "evento", "fecha_inicio", "fecha_fin", "km_inicio", "km_fin",
        ]

    def get_perfil_nombre(self, obj):
        return str(obj.perfil)
