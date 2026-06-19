from rest_framework import serializers

from .models import CategoriaConvenio, ConfiguracionAnual, ConvenioColectivo, DiaFestivo, ResumenHorasAnual


class CategoriaConvenioSerializer(serializers.ModelSerializer):
    convenio_nombre = serializers.CharField(source="convenio.nombre", read_only=True)

    class Meta:
        model = CategoriaConvenio
        fields = [
            "id", "convenio", "convenio_nombre", "nombre",
            "grupo_profesional", "horas_anuales", "salario_base_mensual",
        ]


class ConvenioColectivoSerializer(serializers.ModelSerializer):
    categorias = CategoriaConvenioSerializer(many=True, read_only=True)

    class Meta:
        model = ConvenioColectivo
        fields = [
            "id", "nombre", "ambito", "anio_vigencia", "boe_referencia",
            "horas_anuales_max", "horas_semanales_max", "dias_vacaciones_anuales",
            "horas_extra_max_anuales", "descanso_minimo_entre_jornadas_horas",
            "activo", "categorias",
        ]


class ResumenHorasAnualSerializer(serializers.ModelSerializer):
    perfil_nombre = serializers.SerializerMethodField()
    diferencia_horas = serializers.SerializerMethodField()

    class Meta:
        model = ResumenHorasAnual
        fields = [
            "id", "perfil", "perfil_nombre", "anio",
            "horas_convenio_asignadas", "horas_trabajadas", "horas_extra",
            "horas_ausencia_justificada", "horas_vacaciones_disfrutadas",
            "diferencia_horas", "ultima_actualizacion",
        ]

    def get_perfil_nombre(self, obj):
        return str(obj.perfil)

    def get_diferencia_horas(self, obj):
        return obj.diferencia_horas


class DiaFestivoSerializer(serializers.ModelSerializer):
    class Meta:
        model = DiaFestivo
        fields = ["id", "fecha", "nombre", "tipo"]


class ConfiguracionAnualSerializer(serializers.ModelSerializer):
    convenio_nombre = serializers.CharField(source="convenio.nombre", read_only=True, default=None)
    completado_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = ConfiguracionAnual
        fields = [
            "id", "anio", "convenio", "convenio_nombre", "completado",
            "completado_por", "completado_por_nombre", "completado_en", "notas",
        ]
        read_only_fields = ["completado", "completado_por", "completado_en"]

    def get_completado_por_nombre(self, obj):
        return str(obj.completado_por) if obj.completado_por else None


class EstadoWizardSerializer(serializers.Serializer):
    anio = serializers.IntegerField()
    debe_mostrarse = serializers.BooleanField()
    configuracion_existe = serializers.BooleanField()
    completado = serializers.BooleanField()
    convenio_activo_id = serializers.IntegerField(allow_null=True)
    convenio_activo_nombre = serializers.CharField(allow_null=True)
    festivos_cargados = serializers.IntegerField()


class ConfirmarConvenioWizardSerializer(serializers.Serializer):
    anio = serializers.IntegerField(required=False)
    convenio = serializers.PrimaryKeyRelatedField(queryset=ConvenioColectivo.objects.all())


class GuardarFestivosWizardSerializer(serializers.Serializer):
    anio = serializers.IntegerField(required=False)
    festivos = DiaFestivoSerializer(many=True)


class CompletarWizardSerializer(serializers.Serializer):
    anio = serializers.IntegerField(required=False)
