import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """
    Usuario base del sistema. Extiende AbstractUser para añadir
    campos propios.
    """
    email = models.EmailField(unique=True)
    must_change_password = models.BooleanField(default=False)

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["email"]

    def __str__(self):
        return self.get_full_name() or self.username


class EmpresaExterna(models.Model):
    """
    Empresa subcontratada cuyos trabajadores son 'externos':
    tienen acceso reducido al sistema.
    """
    nombre = models.CharField(max_length=150)
    cif = models.CharField(max_length=20, unique=True)
    contacto_nombre = models.CharField(max_length=150, blank=True)
    contacto_telefono = models.CharField(max_length=30, blank=True)
    contacto_email = models.EmailField(blank=True)
    activa = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Empresa externa"
        verbose_name_plural = "Empresas externas"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class PerfilUsuario(models.Model):
    """
    Información profesional/personal del usuario. 1:1 con User.
    Cada usuario solo puede ver su propio perfil (salvo admin/supervisor).
    """

    class TipoTrabajador(models.TextChoices):
        INTERNO = "interno", "Interno"
        EXTERNO = "externo", "Externo"

    class RolSistema(models.TextChoices):
        ADMIN = "admin", "Administrador"
        GESTOR_RRHH = "gestor_rrhh", "Gestor RRHH"
        SUPERVISOR = "supervisor", "Supervisor"
        TRABAJADOR = "trabajador", "Trabajador"

    class TipoJornada(models.TextChoices):
        COMPLETA = "completa", "Jornada completa"
        MEDIA = "media", "Media jornada"
        POR_HORAS = "por_horas", "Por horas"
        PERSONALIZADA = "personalizada", "Personalizada (horas semanales a medida)"

    class PatronSemanal(models.TextChoices):
        LUNES_VIERNES = "lunes_viernes", "Lunes a viernes"
        LUNES_SABADO = "lunes_sabado", "Lunes a sábado"
        LUNES_DOMINGO = "lunes_domingo", "Lunes a domingo (turnos rotativos)"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil"
    )

    # Identificación
    nombre = models.CharField(max_length=100)
    apellidos = models.CharField(max_length=150)
    dni_nie = models.CharField(max_length=15, unique=True)
    telefono = models.CharField(max_length=20, blank=True)
    direccion = models.CharField(max_length=255, blank=True)
    foto = models.ImageField(upload_to="perfiles/", blank=True, null=True)

    # Clasificación laboral
    tipo = models.CharField(
        max_length=10, choices=TipoTrabajador.choices, default=TipoTrabajador.INTERNO
    )
    rol = models.CharField(
        max_length=15, choices=RolSistema.choices, default=RolSistema.TRABAJADOR
    )
    empresa_externa = models.ForeignKey(
        EmpresaExterna,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="trabajadores",
        help_text="Solo aplica si tipo = externo",
    )
    categoria_convenio = models.ForeignKey(
        "convenios.CategoriaConvenio",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="trabajadores",
    )
    supervisor = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="subordinados",
    )

    # Contrato
    fecha_alta = models.DateField()
    fecha_baja = models.DateField(null=True, blank=True)
    tipo_jornada = models.CharField(
        max_length=15, choices=TipoJornada.choices, default=TipoJornada.COMPLETA,
        help_text="Naturaleza del contrato: completa, media jornada, por horas o personalizada",
    )
    patron_semanal = models.CharField(
        max_length=15, choices=PatronSemanal.choices, default=PatronSemanal.LUNES_VIERNES,
        help_text="Días de la semana que comprende su jornada habitual, usado para calcular descansos y congelación de horas en bloqueos",
    )
    horas_semanales_contrato = models.DecimalField(
        max_digits=5, decimal_places=2, default=40,
        help_text="Horas semanales reales del contrato (permite valores a medida, no solo 20/40)",
    )
    horas_anuales_override = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Si se rellena, sobreescribe las horas anuales de la categoría de convenio",
    )

    # Estado de cuenta
    bloqueado = models.BooleanField(default=False)
    motivo_bloqueo = models.CharField(max_length=255, blank=True)
    bloqueado_en = models.DateTimeField(null=True, blank=True)
    bloqueado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="bloqueos_realizados",
    )

    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Perfil de usuario"
        verbose_name_plural = "Perfiles de usuario"
        ordering = ["apellidos", "nombre"]

    def __str__(self):
        return f"{self.nombre} {self.apellidos}"

    @property
    def es_externo(self):
        return self.tipo == self.TipoTrabajador.EXTERNO

    @property
    def dias_laborables_semana(self):
        """
        Número de días/semana que comprende el patrón laboral del
        trabajador, usado para repartir las horas semanales en horas
        diarias (p.ej. al congelar horas en un bloqueo de calendario).
        """
        return {
            self.PatronSemanal.LUNES_VIERNES: 5,
            self.PatronSemanal.LUNES_SABADO: 6,
            self.PatronSemanal.LUNES_DOMINGO: 7,
        }.get(self.patron_semanal, 5)

    @property
    def horas_anuales_convenio(self):
        """
        Devuelve las horas anuales aplicables: override personal si existe,
        si no las de su categoría de convenio.
        """
        if self.horas_anuales_override is not None:
            return self.horas_anuales_override
        if self.categoria_convenio:
            return self.categoria_convenio.horas_anuales
        return None


class TokenRecuperacionPassword(models.Model):
    """
    Token de un solo uso para recuperación de contraseña por email.
    """
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tokens_password"
    )
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    creado_en = models.DateTimeField(auto_now_add=True)
    expira_en = models.DateTimeField()
    usado = models.BooleanField(default=False)

    class Meta:
        verbose_name = "Token de recuperación de contraseña"
        verbose_name_plural = "Tokens de recuperación de contraseña"

    def __str__(self):
        return f"Token para {self.user} ({'usado' if self.usado else 'activo'})"
