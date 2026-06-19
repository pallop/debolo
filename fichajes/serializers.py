from rest_framework import serializers

from .models import Fichaje


class FichajeSerializer(serializers.ModelSerializer):
    perfil_nombre = serializers.SerializerMethodField()

    class Meta:
        model = Fichaje
        fields = [
            "id", "perfil", "perfil_nombre", "tipo", "timestamp",
            "latitud", "longitud", "precision_metros", "direccion_resuelta",
            "dispositivo", "ip_address", "evento_asociado",
            "valido", "editado_manualmente", "editado_por", "motivo_edicion",
            "creado_en",
        ]
        read_only_fields = [
            "perfil", "ip_address", "valido",
            "editado_manualmente", "editado_por", "creado_en",
        ]

    def get_perfil_nombre(self, obj):
        return str(obj.perfil)


class CrearFichajeSerializer(serializers.ModelSerializer):
    """
    Serializer usado por el propio trabajador para registrar un fichaje
    desde la web/app móvil. El perfil, ip y validez de geozona se
    completan en la vista.
    """

    class Meta:
        model = Fichaje
        fields = [
            "id", "tipo", "timestamp", "latitud", "longitud",
            "precision_metros", "direccion_resuelta", "dispositivo",
            "evento_asociado", "valido",
        ]
        read_only_fields = ["id", "valido"]


class EditarFichajeSerializer(serializers.ModelSerializer):
    """
    Serializer de uso exclusivo administrativo para corregir fichajes.
    Exige indicar siempre un motivo, que se registra junto al log de
    auditoría general.
    """
    motivo_edicion = serializers.CharField(required=True, allow_blank=False)

    class Meta:
        model = Fichaje
        fields = [
            "tipo", "timestamp", "latitud", "longitud",
            "evento_asociado", "motivo_edicion",
        ]
