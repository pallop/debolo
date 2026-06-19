from django.conf import settings
from django.db import models


class CredencialGoogleCalendar(models.Model):
    """
    Credenciales OAuth2 de Google Calendar asociadas a un usuario.

    Cada usuario (normalmente administración, pero también puede usarlo
    cualquier trabajador que quiera ver sus eventos en su Google
    Calendar personal) conecta su propia cuenta de Google. Los tokens
    se almacenan cifrados a nivel de transporte (HTTPS) y de acceso
    (solo accesibles vía API autenticada); en este modelo se guardan
    en claro a nivel de BBDD, por lo que el acceso a la tabla debe
    restringirse (permisos de BBDD / backups cifrados).
    """
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="credencial_google_calendar"
    )

    access_token = models.TextField()
    refresh_token = models.TextField()
    token_expiry = models.DateTimeField()
    scope = models.CharField(max_length=255, blank=True)

    calendar_id = models.CharField(
        max_length=255,
        default="primary",
        help_text="ID del calendario de Google donde se sincronizan los eventos",
    )

    sincronizacion_activa = models.BooleanField(default=True)
    ultima_sincronizacion = models.DateTimeField(null=True, blank=True)

    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Credencial de Google Calendar"
        verbose_name_plural = "Credenciales de Google Calendar"

    def __str__(self):
        return f"Google Calendar de {self.user}"
