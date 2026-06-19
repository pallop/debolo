from rest_framework import serializers

from .models import ConsentimientoPactoExterno, FichajeManualExterno, PactoJornadaExterno


class PactoJornadaExternoSerializer(serializers.ModelSerializer):
    perfil_nombre = serializers.SerializerMethodField()
    evento_titulo = serializers.CharField(source="evento.titulo", read_only=True, default=None)
    resumen_corto = serializers.CharField(read_only=True)
    tiene_enlace_consentimiento = serializers.SerializerMethodField()

    class Meta:
        model = PactoJornadaExterno
        fields = [
            "id", "perfil", "perfil_nombre", "evento", "evento_titulo",
            "tipo_calculo", "numero_jornadas", "horas_pactadas", "notas", "resumen_corto",
            "creado_por", "creado_en",
            "confirmado_administracion", "confirmado_administracion_en",
            "confirmado_trabajador", "confirmado_trabajador_en",
            "tiene_enlace_consentimiento",
        ]
        read_only_fields = [
            "creado_por", "creado_en",
            "confirmado_administracion", "confirmado_administracion_en",
            "confirmado_trabajador", "confirmado_trabajador_en",
        ]

    def get_perfil_nombre(self, obj):
        return str(obj.perfil)

    def get_tiene_enlace_consentimiento(self, obj):
        return hasattr(obj, "consentimiento_enlace")

    def validate(self, data):
        perfil = data.get("perfil") or getattr(self.instance, "perfil", None)
        if perfil and not perfil.es_externo:
            raise serializers.ValidationError(
                "Solo se pueden definir pactos de jornada para trabajadores externos."
            )
        tipo_calculo = data.get("tipo_calculo")
        if tipo_calculo == PactoJornadaExterno.TipoCalculo.POR_JORNADAS and data.get("numero_jornadas") is None:
            raise serializers.ValidationError({"numero_jornadas": "Obligatorio para este tipo de cálculo."})
        if tipo_calculo == PactoJornadaExterno.TipoCalculo.POR_HORAS and data.get("horas_pactadas") is None:
            raise serializers.ValidationError({"horas_pactadas": "Obligatorio para este tipo de cálculo."})
        return data


class CrearPactoJornadaExternoSerializer(serializers.Serializer):
    """
    Usado por administración para registrar un nuevo pacto (siempre
    crea un registro nuevo, nunca edita uno existente, preservando el
    histórico). Opcionalmente genera el enlace público de
    consentimiento para el trabajador.
    """
    perfil = serializers.PrimaryKeyRelatedField(
        queryset=PactoJornadaExterno._meta.get_field("perfil").related_model.objects.filter(tipo="externo")
    )
    evento = serializers.PrimaryKeyRelatedField(
        queryset=PactoJornadaExterno._meta.get_field("evento").related_model.objects.all(),
        required=False, allow_null=True,
    )
    tipo_calculo = serializers.ChoiceField(choices=PactoJornadaExterno.TipoCalculo.choices)
    numero_jornadas = serializers.DecimalField(max_digits=4, decimal_places=2, required=False, allow_null=True)
    horas_pactadas = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, allow_null=True)
    notas = serializers.CharField(required=False, allow_blank=True)
    generar_enlace_consentimiento = serializers.BooleanField(default=True)

    def validate(self, data):
        if data["tipo_calculo"] == PactoJornadaExterno.TipoCalculo.POR_JORNADAS and data.get("numero_jornadas") is None:
            raise serializers.ValidationError({"numero_jornadas": "Obligatorio para este tipo de cálculo."})
        if data["tipo_calculo"] == PactoJornadaExterno.TipoCalculo.POR_HORAS and data.get("horas_pactadas") is None:
            raise serializers.ValidationError({"horas_pactadas": "Obligatorio para este tipo de cálculo."})
        return data


class ConsentimientoPactoExternoPublicoSerializer(serializers.ModelSerializer):
    """
    Vista pública (sin autenticación) del consentimiento: solo lo
    estrictamente necesario para que el trabajador externo revise el
    acuerdo, sin exponer datos internos.
    """
    perfil_nombre = serializers.SerializerMethodField()
    evento_titulo = serializers.CharField(source="pacto.evento.titulo", read_only=True, default=None)
    tipo_calculo = serializers.CharField(source="pacto.tipo_calculo", read_only=True)
    resumen_corto = serializers.CharField(source="pacto.resumen_corto", read_only=True)
    notas = serializers.CharField(source="pacto.notas", read_only=True)

    class Meta:
        model = ConsentimientoPactoExterno
        fields = [
            "token", "perfil_nombre", "evento_titulo", "tipo_calculo",
            "resumen_corto", "notas", "aceptado", "expira_en",
        ]
        read_only_fields = fields

    def get_perfil_nombre(self, obj):
        return str(obj.pacto.perfil)


class AceptarConsentimientoPublicoSerializer(serializers.Serializer):
    dni_nie = serializers.CharField(max_length=15)


class FichajeManualExternoSerializer(serializers.ModelSerializer):
    perfil_nombre = serializers.SerializerMethodField()
    evento_titulo = serializers.CharField(source="evento.titulo", read_only=True)

    class Meta:
        model = FichajeManualExterno
        fields = [
            "id", "perfil", "perfil_nombre", "evento", "evento_titulo",
            "tipo_registro", "numero_jornadas", "hora_entrada", "hora_salida",
            "registrado_por", "notas", "creado_en",
        ]
        read_only_fields = ["registrado_por", "creado_en"]

    def get_perfil_nombre(self, obj):
        return str(obj.perfil)

    def validate(self, data):
        perfil = data.get("perfil") or getattr(self.instance, "perfil", None)
        if perfil and not perfil.es_externo:
            raise serializers.ValidationError("El fichaje manual solo aplica a trabajadores externos.")

        tipo_registro = data.get("tipo_registro")
        if tipo_registro == FichajeManualExterno.TipoRegistro.JORNADA_COMPLETA and data.get("numero_jornadas") is None:
            raise serializers.ValidationError({"numero_jornadas": "Obligatorio para este tipo de registro."})
        if tipo_registro == FichajeManualExterno.TipoRegistro.HORAS_EXACTAS:
            if not data.get("hora_entrada") or not data.get("hora_salida"):
                raise serializers.ValidationError("Debes indicar hora de entrada y salida.")
            if data["hora_salida"] <= data["hora_entrada"]:
                raise serializers.ValidationError("La hora de salida debe ser posterior a la de entrada.")
        return data
