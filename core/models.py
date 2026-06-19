from django.conf import settings
from django.db import models


class Notificacion(models.Model):
    """
    Notificación in-app para el usuario (futuro: disparará push vía FCM
    desde la app móvil).
    """

    class Tipo(models.TextChoices):
        SOLICITUD_AUSENCIA = "solicitud_ausencia", "Solicitud de ausencia"
        ASIGNACION_EVENTO = "asignacion_evento", "Asignación de evento"
        FICHAJE = "fichaje", "Fichaje"
        BLOQUEO = "bloqueo", "Bloqueo de usuario"
        PACTO_JORNADA = "pacto_jornada", "Pacto de jornada"
        SISTEMA = "sistema", "Sistema"

    destinatario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notificaciones"
    )
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    mensaje = models.CharField(max_length=255)
    leida = models.BooleanField(default=False)
    enlace_relacionado = models.CharField(max_length=255, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Notificación"
        verbose_name_plural = "Notificaciones"
        ordering = ["-creado_en"]

    def __str__(self):
        return f"{self.destinatario} - {self.get_tipo_display()}"


class LogAuditoria(models.Model):
    """
    Registro de acciones administrativas sensibles (edición de fichajes,
    bloqueos de usuario, cambios de asignación, resoluciones de
    ausencias, etc.). Obligatorio conservar mín. 4 años junto a los
    fichajes (RD-ley 8/2019).
    """
    usuario_accion = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="acciones_realizadas",
    )
    usuario_afectado = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acciones_recibidas",
    )
    accion = models.CharField(max_length=255)
    modelo_afectado = models.CharField(max_length=100, blank=True)
    objeto_id = models.CharField(max_length=50, blank=True)
    detalle = models.TextField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Registro de auditoría"
        verbose_name_plural = "Registros de auditoría"
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["modelo_afectado", "objeto_id"]),
        ]

    def __str__(self):
        return f"{self.usuario_accion} - {self.accion} ({self.timestamp:%d/%m/%Y %H:%M})"
