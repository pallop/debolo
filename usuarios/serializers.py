from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import EmpresaExterna, PerfilUsuario

User = get_user_model()


class EmpresaExternaSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmpresaExterna
        fields = [
            "id", "nombre", "cif", "contacto_nombre",
            "contacto_telefono", "contacto_email", "activa",
        ]


class PerfilUsuarioPublicoSerializer(serializers.ModelSerializer):
    """
    Información mínima visible para trabajadores externos sobre otros
    usuarios (p.ej. compañeros asignados al mismo evento).
    """
    nombre_completo = serializers.SerializerMethodField()

    class Meta:
        model = PerfilUsuario
        fields = ["id", "nombre_completo", "tipo", "foto"]

    def get_nombre_completo(self, obj):
        return f"{obj.nombre} {obj.apellidos}"


class PerfilUsuarioSerializer(serializers.ModelSerializer):
    """
    Serializer completo del perfil, usado por el propio usuario (lectura
    de su perfil) y por administración (lectura/escritura de cualquiera).
    """
    email = serializers.EmailField(source="user.email", read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)
    horas_anuales_convenio = serializers.SerializerMethodField()
    empresa_externa_nombre = serializers.CharField(
        source="empresa_externa.nombre", read_only=True
    )
    categoria_convenio_nombre = serializers.CharField(
        source="categoria_convenio.nombre", read_only=True, default=None
    )

    class Meta:
        model = PerfilUsuario
        fields = [
            "id", "user", "email", "username",
            "nombre", "apellidos", "dni_nie", "telefono", "direccion", "foto",
            "tipo", "rol", "empresa_externa", "empresa_externa_nombre",
            "categoria_convenio", "categoria_convenio_nombre", "supervisor",
            "fecha_alta", "fecha_baja",
            "tipo_jornada", "patron_semanal",
            "horas_semanales_contrato", "horas_anuales_override",
            "horas_anuales_convenio",
            "bloqueado", "motivo_bloqueo",
        ]
        read_only_fields = ["user"]

    def get_horas_anuales_convenio(self, obj):
        return obj.horas_anuales_convenio


class PerfilUsuarioMinimoSerializer(serializers.ModelSerializer):
    """
    Vista reducida para trabajadores externos: solo lo básico y
    necesario, sin datos de convenio, horas, ni estado de bloqueo.
    """
    email = serializers.EmailField(source="user.email", read_only=True)
    nombre_completo = serializers.SerializerMethodField()

    class Meta:
        model = PerfilUsuario
        fields = ["id", "nombre_completo", "email", "telefono", "tipo", "foto"]

    def get_nombre_completo(self, obj):
        return f"{obj.nombre} {obj.apellidos}"


class CrearUsuarioSerializer(serializers.Serializer):
    """
    Serializer usado por administración para dar de alta un usuario
    completo (User + PerfilUsuario) en una sola petición.
    """
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)

    nombre = serializers.CharField(max_length=100)
    apellidos = serializers.CharField(max_length=150)
    dni_nie = serializers.CharField(max_length=15)
    telefono = serializers.CharField(max_length=20, required=False, allow_blank=True)
    direccion = serializers.CharField(max_length=255, required=False, allow_blank=True)

    tipo = serializers.ChoiceField(choices=PerfilUsuario.TipoTrabajador.choices)
    rol = serializers.ChoiceField(
        choices=PerfilUsuario.RolSistema.choices, default=PerfilUsuario.RolSistema.TRABAJADOR
    )
    empresa_externa = serializers.PrimaryKeyRelatedField(
        queryset=EmpresaExterna.objects.all(), required=False, allow_null=True
    )
    categoria_convenio = serializers.PrimaryKeyRelatedField(
        queryset=PerfilUsuario._meta.get_field("categoria_convenio").related_model.objects.all(),
        required=False, allow_null=True,
    )
    supervisor = serializers.PrimaryKeyRelatedField(
        queryset=PerfilUsuario.objects.all(), required=False, allow_null=True
    )
    fecha_alta = serializers.DateField()
    tipo_jornada = serializers.ChoiceField(
        choices=PerfilUsuario.TipoJornada.choices, default=PerfilUsuario.TipoJornada.COMPLETA
    )
    patron_semanal = serializers.ChoiceField(
        choices=PerfilUsuario.PatronSemanal.choices, default=PerfilUsuario.PatronSemanal.LUNES_VIERNES
    )
    horas_semanales_contrato = serializers.DecimalField(
        max_digits=5, decimal_places=2, default=40
    )
    horas_anuales_override = serializers.DecimalField(
        max_digits=6, decimal_places=2, required=False, allow_null=True
    )

    def validate(self, data):
        if User.objects.filter(username=data["username"]).exists():
            raise serializers.ValidationError({"username": "Ya existe un usuario con ese nombre."})
        if User.objects.filter(email=data["email"]).exists():
            raise serializers.ValidationError({"email": "Ya existe un usuario con ese email."})
        if PerfilUsuario.objects.filter(dni_nie=data["dni_nie"]).exists():
            raise serializers.ValidationError({"dni_nie": "Ya existe un perfil con ese DNI/NIE."})
        if data["tipo"] == PerfilUsuario.TipoTrabajador.EXTERNO and not data.get("empresa_externa"):
            raise serializers.ValidationError(
                {"empresa_externa": "Obligatorio para trabajadores externos."}
            )
        return data

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User.objects.create_user(
            username=validated_data.pop("username"),
            email=validated_data.pop("email"),
            password=password,
            must_change_password=True,
        )
        perfil = PerfilUsuario.objects.create(user=user, **validated_data)
        return perfil
