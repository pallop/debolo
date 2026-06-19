from rest_framework import serializers

from .models import (
    AsignacionEvento,
    BloqueoCalendario,
    ChecklistItemEvento,
    DiaSolicitado,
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


class GeoZonaSerializer(serializers.ModelSerializer):
    class Meta:
        model = GeoZona
        fields = ["id", "nombre", "latitud", "longitud", "radio_metros", "activa"]


class ProyectoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Proyecto
        fields = ["id", "nombre", "codigo", "cliente", "activo"]


class RolProduccionSerializer(serializers.ModelSerializer):
    class Meta:
        model = RolProduccion
        fields = ["id", "nombre", "descripcion", "es_encargado_evento", "activo", "orden"]


class RolHabilitadoSerializer(serializers.ModelSerializer):
    rol_nombre = serializers.CharField(source="rol.nombre", read_only=True)
    perfil_nombre = serializers.SerializerMethodField()

    class Meta:
        model = RolHabilitado
        fields = ["id", "perfil", "perfil_nombre", "rol", "rol_nombre", "nivel"]

    def get_perfil_nombre(self, obj):
        return str(obj.perfil)


class DisponibilidadNoLaboralSerializer(serializers.ModelSerializer):
    class Meta:
        model = DisponibilidadNoLaboral
        fields = ["id", "perfil", "fecha_inicio", "fecha_fin", "motivo", "creado_en"]
        read_only_fields = ["creado_en"]

    def validate(self, data):
        fecha_inicio = data.get("fecha_inicio") or getattr(self.instance, "fecha_inicio", None)
        fecha_fin = data.get("fecha_fin") or getattr(self.instance, "fecha_fin", None)
        if fecha_inicio and fecha_fin and fecha_fin <= fecha_inicio:
            raise serializers.ValidationError(
                "La fecha de fin debe ser posterior a la fecha de inicio."
            )
        return data


class AsignacionEventoSerializer(serializers.ModelSerializer):
    perfil_nombre = serializers.SerializerMethodField()
    rol_nombre = serializers.CharField(source="rol.nombre", read_only=True, default=None)

    class Meta:
        model = AsignacionEvento
        fields = [
            "id", "evento", "perfil", "perfil_nombre",
            "rol", "rol_nombre", "confirmado", "creado_en",
        ]
        read_only_fields = ["creado_en"]

    def get_perfil_nombre(self, obj):
        return str(obj.perfil)

    def validate(self, data):
        """
        Reutiliza la validación de solapamiento del modelo para devolver
        un error legible desde la API en lugar de un IntegrityError, y
        avisa (sin bloquear) si el perfil no tiene el rol habilitado.
        """
        evento = data.get("evento") or getattr(self.instance, "evento", None)
        perfil = data.get("perfil") or getattr(self.instance, "perfil", None)

        solapadas = AsignacionEvento.objects.filter(
            perfil=perfil,
            evento__fecha_inicio__lt=evento.fecha_fin,
            evento__fecha_fin__gt=evento.fecha_inicio,
        )
        if self.instance:
            solapadas = solapadas.exclude(pk=self.instance.pk)

        if solapadas.exists():
            raise serializers.ValidationError(
                "Este trabajador ya tiene un evento asignado que se solapa con estas fechas."
            )
        return data


class AsignacionEventoLoteItemSerializer(serializers.Serializer):
    """
    Un único elemento dentro de una asignación en bloque: un trabajador
    y, opcionalmente, el rol que desempeñará.
    """
    perfil = serializers.PrimaryKeyRelatedField(
        queryset=AsignacionEvento._meta.get_field("perfil").related_model.objects.all()
    )
    rol = serializers.PrimaryKeyRelatedField(
        queryset=RolProduccion.objects.all(), required=False, allow_null=True
    )


class AsignacionEventoLoteSerializer(serializers.Serializer):
    """
    Asigna varios trabajadores a un mismo evento en una sola petición
    (asignación en bloque). Cada fila se valida de forma independiente;
    los fallos de unas no impiden el resto.
    """
    evento = serializers.PrimaryKeyRelatedField(queryset=EventoTrabajo.objects.all())
    asignaciones = AsignacionEventoLoteItemSerializer(many=True)


class HistorialFaseEventoSerializer(serializers.ModelSerializer):
    cambiado_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = HistorialFaseEvento
        fields = [
            "id", "fase_anterior", "fase_nueva",
            "cambiado_por", "cambiado_por_nombre", "notas", "creado_en",
        ]
        read_only_fields = fields

    def get_cambiado_por_nombre(self, obj):
        return str(obj.cambiado_por) if obj.cambiado_por else None


class ChecklistItemEventoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChecklistItemEvento
        fields = ["id", "evento", "texto", "completado", "completado_por", "completado_en", "orden"]
        read_only_fields = ["completado_por", "completado_en"]


class MemoriaEventoSerializer(serializers.ModelSerializer):
    creado_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = MemoriaEvento
        fields = [
            "id", "evento", "notas", "valoracion",
            "creado_por", "creado_por_nombre", "creado_en", "actualizado_en",
        ]
        read_only_fields = ["creado_por", "creado_en", "actualizado_en"]

    def get_creado_por_nombre(self, obj):
        return str(obj.creado_por) if obj.creado_por else None


class ClonarEventoSerializer(serializers.Serializer):
    """
    Crea un nuevo evento a partir de uno existente (plantilla o evento
    cíclico anterior), con las mismas fechas desplazadas a las nuevas
    indicadas aquí.
    """
    fecha_inicio = serializers.DateTimeField()
    fecha_fin = serializers.DateTimeField()
    titulo = serializers.CharField(required=False, allow_blank=True)

    def validate(self, data):
        if data["fecha_fin"] <= data["fecha_inicio"]:
            raise serializers.ValidationError("La fecha de fin debe ser posterior a la de inicio.")
        return data


class EventoTrabajoSerializer(serializers.ModelSerializer):
    asignaciones = AsignacionEventoSerializer(many=True, read_only=True)
    historial_fases = HistorialFaseEventoSerializer(many=True, read_only=True)
    checklist = ChecklistItemEventoSerializer(many=True, read_only=True)
    memoria = MemoriaEventoSerializer(read_only=True)
    encargado_nombre = serializers.SerializerMethodField()
    clonado_desde_titulo = serializers.CharField(source="clonado_desde.titulo", read_only=True, default=None)

    class Meta:
        model = EventoTrabajo
        fields = [
            "id", "titulo", "descripcion", "fecha_inicio", "fecha_fin",
            "ubicacion", "geozona", "proyecto", "fase",
            "encargado", "encargado_nombre",
            "presupuesto_estimado", "importe_facturado",
            "es_plantilla", "clonado_desde", "clonado_desde_titulo",
            "google_calendar_event_id", "creado_por", "creado_en",
            "asignaciones", "historial_fases", "checklist", "memoria",
        ]
        read_only_fields = ["creado_por", "creado_en", "google_calendar_event_id", "fase"]

    def get_encargado_nombre(self, obj):
        return str(obj.encargado) if obj.encargado else None

    def validate(self, data):
        fecha_inicio = data.get("fecha_inicio") or getattr(self.instance, "fecha_inicio", None)
        fecha_fin = data.get("fecha_fin") or getattr(self.instance, "fecha_fin", None)
        if fecha_inicio and fecha_fin and fecha_fin <= fecha_inicio:
            raise serializers.ValidationError(
                "La fecha de fin debe ser posterior a la fecha de inicio."
            )
        return data


class EventoTrabajoMinimoSerializer(serializers.ModelSerializer):
    """
    Vista reducida del evento para trabajadores externos: sin proyecto,
    presupuesto ni historial; solo lo esencial para acudir.
    """

    class Meta:
        model = EventoTrabajo
        fields = ["id", "titulo", "fecha_inicio", "fecha_fin", "ubicacion", "fase"]


class CambiarFaseEventoSerializer(serializers.Serializer):
    """
    Cambia la fase de un evento. La validación de qué transiciones son
    legales se delega en EventoTrabajo.transicion_fase_permitida() en
    la vista, para poder dar un mensaje de error más específico.
    """
    fase = serializers.ChoiceField(choices=EventoTrabajo.Fase.choices)
    notas = serializers.CharField(required=False, allow_blank=True)


class BloqueoCalendarioSerializer(serializers.ModelSerializer):
    class Meta:
        model = BloqueoCalendario
        fields = [
            "id", "perfil", "fecha_inicio", "fecha_fin", "motivo",
            "horas_congeladas", "descanso_respetado", "creado_por", "creado_en",
        ]
        read_only_fields = ["creado_por", "creado_en", "horas_congeladas", "descanso_respetado"]

    def validate(self, data):
        fecha_inicio = data.get("fecha_inicio") or getattr(self.instance, "fecha_inicio", None)
        fecha_fin = data.get("fecha_fin") or getattr(self.instance, "fecha_fin", None)
        if fecha_inicio and fecha_fin and fecha_fin < fecha_inicio:
            raise serializers.ValidationError(
                "La fecha de fin no puede ser anterior a la de inicio."
            )
        return data


class DiaSolicitadoSerializer(serializers.ModelSerializer):
    class Meta:
        model = DiaSolicitado
        fields = ["id", "fecha", "jornada_completa", "horas_solicitadas"]


class SolicitudAusenciaSerializer(serializers.ModelSerializer):
    dias = DiaSolicitadoSerializer(many=True, required=False)
    perfil_nombre = serializers.SerializerMethodField()

    class Meta:
        model = SolicitudAusencia
        fields = [
            "id", "perfil", "perfil_nombre", "tipo", "estado",
            "fecha_inicio", "fecha_fin", "motivo_solicitud", "motivo_respuesta",
            "resuelto_por", "fecha_resolucion", "creado_en", "dias",
        ]
        read_only_fields = [
            "perfil", "estado", "motivo_respuesta",
            "resuelto_por", "fecha_resolucion", "creado_en",
        ]

    def validate(self, data):
        fecha_inicio = data.get("fecha_inicio") or getattr(self.instance, "fecha_inicio", None)
        fecha_fin = data.get("fecha_fin") or getattr(self.instance, "fecha_fin", None)
        if fecha_inicio and fecha_fin and fecha_fin < fecha_inicio:
            raise serializers.ValidationError(
                "La fecha de fin no puede ser anterior a la de inicio."
            )
        return data

    def create(self, validated_data):
        dias_data = validated_data.pop("dias", [])
        solicitud = SolicitudAusencia.objects.create(**validated_data)
        for dia in dias_data:
            DiaSolicitado.objects.create(solicitud=solicitud, **dia)
        return solicitud

    def get_perfil_nombre(self, obj):
        return str(obj.perfil)


class AsignarVacacionesEnBloqueSerializer(serializers.Serializer):
    """
    Permite a administración fijar las mismas fechas de vacaciones a
    varios trabajadores a la vez (p.ej. cierre de empresa enviando a
    toda la plantilla de golpe). El límite legal de porcentaje máximo
    de vacaciones fijadas unilateralmente se valida para cada
    trabajador antes de crear nada: si alguno lo supera, no se crea
    ninguna solicitud.
    """
    perfiles = serializers.PrimaryKeyRelatedField(
        queryset=SolicitudAusencia._meta.get_field("perfil").related_model.objects.all(),
        many=True,
    )
    fecha_inicio = serializers.DateField()
    fecha_fin = serializers.DateField()
    motivo = serializers.CharField(required=False, allow_blank=True)
    fijada_por_empresa = serializers.BooleanField(default=True)

    def validate(self, data):
        if data["fecha_fin"] < data["fecha_inicio"]:
            raise serializers.ValidationError("La fecha de fin no puede ser anterior a la de inicio.")
        if not data["perfiles"]:
            raise serializers.ValidationError("Debes seleccionar al menos un trabajador.")
        return data


class ResolverSolicitudAusenciaSerializer(serializers.Serializer):
    """
    Usado por administración/supervisor para aprobar o denegar una
    solicitud. Si se deniega, el motivo es obligatorio.
    """
    estado = serializers.ChoiceField(
        choices=[SolicitudAusencia.Estado.APROBADO, SolicitudAusencia.Estado.DENEGADO]
    )
    motivo_respuesta = serializers.CharField(required=False, allow_blank=True)

    def validate(self, data):
        if data["estado"] == SolicitudAusencia.Estado.DENEGADO and not data.get("motivo_respuesta"):
            raise serializers.ValidationError(
                {"motivo_respuesta": "Debes indicar el motivo de la denegación."}
            )
        return data


class IrregularidadSerializer(serializers.ModelSerializer):
    perfil_nombre = serializers.SerializerMethodField()
    evento_titulo = serializers.CharField(source="evento.titulo", read_only=True, default=None)

    class Meta:
        model = Irregularidad
        fields = [
            "id", "tipo", "gravedad", "perfil", "perfil_nombre",
            "evento", "evento_titulo", "bloqueo", "descripcion", "detectada_en",
            "resuelta", "resuelta_por", "notas_resolucion", "fecha_resolucion",
        ]
        read_only_fields = [
            "tipo", "gravedad", "perfil", "evento", "bloqueo",
            "descripcion", "detectada_en",
        ]

    def get_perfil_nombre(self, obj):
        return str(obj.perfil)


class ResolverIrregularidadSerializer(serializers.Serializer):
    notas_resolucion = serializers.CharField(required=False, allow_blank=True)


class SugerenciaPersonalSerializer(serializers.Serializer):
    """
    Una sugerencia individual devuelta por el motor de sugerencia de
    personal: quién, por qué se sugiere y con qué puntuación.
    """
    perfil = serializers.IntegerField()
    nombre = serializers.CharField()
    rol_nivel = serializers.IntegerField(allow_null=True)
    diferencia_horas = serializers.DecimalField(max_digits=7, decimal_places=2, allow_null=True)
    irregularidades_recientes = serializers.IntegerField()
    disponible = serializers.BooleanField()
    puntuacion = serializers.FloatField()
    motivo = serializers.CharField()
