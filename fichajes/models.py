from django.conf import settings
from django.db import models


class Fichaje(models.Model):
    """
    Registro individual de entrada/salida/pausa con geolocalización.
    Inmutable por defecto: cualquier corrección debe hacerse mediante
    una edición administrativa que queda registrada en auditoría
    (ver LogAuditoria en core).
    """

    class Tipo(models.TextChoices):
        ENTRADA = "entrada", "Entrada"
        SALIDA = "salida", "Salida"
        INICIO_PAUSA = "inicio_pausa", "Inicio de pausa"
        FIN_PAUSA = "fin_pausa", "Fin de pausa"

    class Dispositivo(models.TextChoices):
        WEB = "web", "Web"
        IOS = "ios", "iOS"
        ANDROID = "android", "Android"

    perfil = models.ForeignKey(
        "usuarios.PerfilUsuario", on_delete=models.CASCADE, related_name="fichajes"
    )
    tipo = models.CharField(max_length=15, choices=Tipo.choices)
    timestamp = models.DateTimeField()

    # Geolocalización (capturada solo en el momento del fichaje)
    latitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    precision_metros = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    direccion_resuelta = models.CharField(max_length=255, blank=True)

    dispositivo = models.CharField(max_length=10, choices=Dispositivo.choices, default=Dispositivo.WEB)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    evento_asociado = models.ForeignKey(
        "calendario.EventoTrabajo",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fichajes",
    )

    # Validación de zona (no bloquea el fichaje, solo lo marca para revisión)
    valido = models.BooleanField(
        default=True,
        help_text="False si el fichaje se realizó fuera de la geozona esperada",
    )

    # Auditoría de edición manual
    editado_manualmente = models.BooleanField(default=False)
    editado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fichajes_editados",
    )
    motivo_edicion = models.CharField(max_length=255, blank=True)

    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Fichaje"
        verbose_name_plural = "Fichajes"
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["perfil", "timestamp"]),
        ]

    def __str__(self):
        return f"{self.perfil} - {self.get_tipo_display()} @ {self.timestamp:%d/%m/%Y %H:%M}"
