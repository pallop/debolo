from rest_framework import serializers

from .models import CredencialGoogleCalendar


class CredencialGoogleCalendarSerializer(serializers.ModelSerializer):
    class Meta:
        model = CredencialGoogleCalendar
        fields = [
            "id", "calendar_id", "sincronizacion_activa",
            "ultima_sincronizacion", "creado_en",
        ]
        read_only_fields = fields
