import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class PactoJornadaExterno(models.Model):
    """
    Acuerdo de jornada pactado con un trabajador externo: cuántas
    jornadas (o cuántas horas) se ha acordado pagarle/registrarle por
    evento, ya que muchos externos no fichan directamente en el
    sistema y administración necesita una referencia clara de "cómo se
    pactó la última vez" para aplicar el mismo criterio (o uno
    actualizado) en el siguiente evento.

    Hay dos niveles, ambos representados por este mismo modelo:
      - Pacto por defecto del trabajador (evento=None): se aplica a
        cualquier evento que no tenga un pacto específico propio.
      - Pacto específico de un evento concreto (evento=<EventoTrabajo>):
        sobreescribe el pacto por defecto solo para ese evento.

    Cada vez que el pacto cambia se crea un registro NUEVO (no se
    edita el anterior), conservando así el histórico completo. El
    pacto "vigente" de cada nivel es el más reciente.
    """

    class TipoCalculo(models.TextChoices):
        POR_JORNADAS = "por_jornadas", "Número de jornadas completas/medias"
        POR_HORAS = "por_horas", "Horas exactas"

    perfil = models.ForeignKey(
        "usuarios.PerfilUsuario", on_delete=models.CASCADE, related_name="pactos_jornada"
    )
    evento = models.ForeignKey(
        "calendario.EventoTrabajo",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="pactos_jornada",
        help_text="Vacío = pacto por defecto del trabajador, aplicable a cualquier evento sin pacto propio",
    )

    tipo_calculo = models.CharField(max_length=15, choices=TipoCalculo.choices, default=TipoCalculo.POR_JORNADAS)
    numero_jornadas = models.DecimalField(
        max_digits=4, decimal_places=2, null=True, blank=True,
        help_text="P.ej. 1, 1.5, 2 jornadas. Solo si tipo_calculo=por_jornadas",
    )
    horas_pactadas = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        help_text="Horas exactas pactadas. Solo si tipo_calculo=por_horas",
    )
    notas = models.CharField(max_length=255, blank=True)

    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    confirmado_administracion = models.BooleanField(default=False)
    confirmado_administracion_en = models.DateTimeField(null=True, blank=True)
    confirmado_trabajador = models.BooleanField(default=False)
    confirmado_trabajador_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Pacto de jornada (externo)"
        verbose_name_plural = "Pactos de jornada (externos)"
        ordering = ["-creado_en"]

    def __str__(self):
        destino = self.evento.titulo if self.evento else "Pacto por defecto"
        return f"{self.perfil} - {destino} ({self.resumen_corto})"

    def clean(self):
        if not self.perfil.es_externo:
            raise ValidationError("Solo se pueden definir pactos de jornada para trabajadores externos.")
        if self.tipo_calculo == self.TipoCalculo.POR_JORNADAS and self.numero_jornadas is None:
            raise ValidationError("Debes indicar el número de jornadas pactadas.")
        if self.tipo_calculo == self.TipoCalculo.POR_HORAS and self.horas_pactadas is None:
            raise ValidationError("Debes indicar las horas pactadas.")

    @property
    def resumen_corto(self):
        if self.tipo_calculo == self.TipoCalculo.POR_JORNADAS:
            return f"{self.numero_jornadas} jornada(s)"
        return f"{self.horas_pactadas} h"

    @property
    def vigente_y_aceptado(self):
        return self.confirmado_administracion and self.confirmado_trabajador


class ConsentimientoPactoExterno(models.Model):
    """
    Enlace público de un solo uso para que un trabajador externo que NO
    usa la aplicación pueda revisar un PactoJornadaExterno e indicar su
    DNI/NIE junto con un botón de consentimiento, sin necesidad de
    iniciar sesión.
    """
    pacto = models.OneToOneField(
        PactoJornadaExterno, on_delete=models.CASCADE, related_name="consentimiento_enlace"
    )
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

    dni_nie_introducido = models.CharField(max_length=15, blank=True)
    aceptado = models.BooleanField(default=False)
    aceptado_en = models.DateTimeField(null=True, blank=True)
    ip_aceptacion = models.GenericIPAddressField(null=True, blank=True)

    creado_en = models.DateTimeField(auto_now_add=True)
    expira_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Consentimiento de pacto externo"
        verbose_name_plural = "Consentimientos de pacto externo"

    def __str__(self):
        return f"Consentimiento para {self.pacto} ({'aceptado' if self.aceptado else 'pendiente'})"


class FichajeManualExterno(models.Model):
    """
    Registro de horas/jornadas de un trabajador externo introducido
    manualmente por administración o por el encargado/jefe técnico del
    evento, para externos que no usan la aplicación de fichaje.

    Puede expresarse como jornadas completas (según el pacto vigente)
    o como horas de entrada/salida reales, según lo que se haya
    podido confirmar sobre el terreno.
    """

    class TipoRegistro(models.TextChoices):
        JORNADA_COMPLETA = "jornada_completa", "Jornada(s) completa(s) según pacto"
        HORAS_EXACTAS = "horas_exactas", "Horas de entrada/salida exactas"

    perfil = models.ForeignKey(
        "usuarios.PerfilUsuario", on_delete=models.CASCADE, related_name="fichajes_manuales"
    )
    evento = models.ForeignKey(
        "calendario.EventoTrabajo", on_delete=models.CASCADE, related_name="fichajes_manuales"
    )

    tipo_registro = models.CharField(max_length=20, choices=TipoRegistro.choices)
    numero_jornadas = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    hora_entrada = models.DateTimeField(null=True, blank=True)
    hora_salida = models.DateTimeField(null=True, blank=True)

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    notas = models.CharField(max_length=255, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Fichaje manual de externo"
        verbose_name_plural = "Fichajes manuales de externos"
        ordering = ["-creado_en"]

    def __str__(self):
        return f"{self.perfil} - {self.evento} ({self.get_tipo_registro_display()})"

    def clean(self):
        if not self.perfil.es_externo:
            raise ValidationError("El fichaje manual solo aplica a trabajadores externos.")
        if self.tipo_registro == self.TipoRegistro.JORNADA_COMPLETA and self.numero_jornadas is None:
            raise ValidationError("Debes indicar el número de jornadas.")
        if self.tipo_registro == self.TipoRegistro.HORAS_EXACTAS:
            if not self.hora_entrada or not self.hora_salida:
                raise ValidationError("Debes indicar hora de entrada y salida.")
            if self.hora_salida <= self.hora_entrada:
                raise ValidationError("La hora de salida debe ser posterior a la de entrada.")
