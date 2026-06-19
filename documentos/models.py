from django.conf import settings
from django.db import models


class Documento(models.Model):
    """
    Documento adjunto polimórfico: hojas de ruta, fichas de vehículo,
    justificantes de estancia, tickets de gasto y partes de material.
    """

    class Tipo(models.TextChoices):
        HOJA_RUTA = "hoja_ruta", "Hoja de ruta"
        VEHICULO = "vehiculo", "Vehículo"
        ESTANCIA = "estancia", "Estancia"
        TICKET = "ticket", "Ticket"
        MATERIAL = "material", "Material"

    class EstadoValidacion(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        VALIDADO = "validado", "Validado"
        RECHAZADO = "rechazado", "Rechazado"

    titulo = models.CharField(max_length=200)
    tipo = models.CharField(max_length=15, choices=Tipo.choices)
    archivo = models.FileField(upload_to="documentos/%Y/%m/")

    evento_asociado = models.ForeignKey(
        "calendario.EventoTrabajo",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="documentos",
    )
    usuario_asociado = models.ForeignKey(
        "usuarios.PerfilUsuario",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="documentos",
    )

    importe = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Importe del gasto, solo aplica a tickets",
    )

    estado_validacion = models.CharField(
        max_length=10, choices=EstadoValidacion.choices, default=EstadoValidacion.PENDIENTE
    )
    notas = models.TextField(blank=True)

    subido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="documentos_subidos"
    )
    fecha_subida = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Documento"
        verbose_name_plural = "Documentos"
        ordering = ["-fecha_subida"]

    def __str__(self):
        return f"{self.get_tipo_display()}: {self.titulo}"


class Vehiculo(models.Model):
    """
    Vehículo de empresa disponible para asignar a trabajadores/eventos.
    """
    matricula = models.CharField(max_length=15, unique=True)
    marca = models.CharField(max_length=50, blank=True)
    modelo = models.CharField(max_length=50, blank=True)
    itv_caducidad = models.DateField(null=True, blank=True)
    seguro_caducidad = models.DateField(null=True, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Vehículo"
        verbose_name_plural = "Vehículos"
        ordering = ["matricula"]

    def __str__(self):
        return f"{self.matricula} ({self.marca} {self.modelo})".strip()


class AsignacionVehiculo(models.Model):
    """
    Asignación temporal de un vehículo a un trabajador, opcionalmente
    vinculada a un evento de trabajo.
    """
    vehiculo = models.ForeignKey(Vehiculo, on_delete=models.CASCADE, related_name="asignaciones")
    perfil = models.ForeignKey(
        "usuarios.PerfilUsuario", on_delete=models.CASCADE, related_name="vehiculos_asignados"
    )
    evento = models.ForeignKey(
        "calendario.EventoTrabajo",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vehiculos_asignados",
    )

    fecha_inicio = models.DateTimeField()
    fecha_fin = models.DateTimeField(null=True, blank=True)
    km_inicio = models.PositiveIntegerField(null=True, blank=True)
    km_fin = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        verbose_name = "Asignación de vehículo"
        verbose_name_plural = "Asignaciones de vehículo"
        ordering = ["-fecha_inicio"]

    def __str__(self):
        return f"{self.vehiculo} -> {self.perfil}"
