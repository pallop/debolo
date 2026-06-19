from django.db import models


class ConvenioColectivo(models.Model):
    """
    Convenio colectivo aplicable (p.ej. Metal Valencia).
    Se modela como tabla para poder actualizarlo cada año sin tocar código.
    """
    nombre = models.CharField(max_length=150)
    ambito = models.CharField(
        max_length=150,
        default="Provincia de Valencia",
        help_text="Ámbito geográfico/sectorial del convenio",
    )
    anio_vigencia = models.PositiveIntegerField()
    boe_referencia = models.CharField(
        max_length=255,
        blank=True,
        help_text="Referencia de publicación oficial (BOP/BOE) para trazabilidad",
    )

    # Valores generales (pueden ser sobreescritos por categoría)
    horas_anuales_max = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        help_text="Jornada anual máxima en horas según el convenio",
    )
    horas_semanales_max = models.DecimalField(max_digits=5, decimal_places=2, default=40)
    dias_vacaciones_anuales = models.PositiveSmallIntegerField(default=30)

    # Límites legales (Estatuto de los Trabajadores)
    horas_extra_max_anuales = models.PositiveSmallIntegerField(
        default=80,
        help_text="Límite legal de horas extraordinarias por año (ET art. 35)",
    )
    descanso_minimo_entre_jornadas_horas = models.PositiveSmallIntegerField(default=12)
    porcentaje_max_vacaciones_fijadas_empresa = models.PositiveSmallIntegerField(
        default=50,
        help_text=(
            "Porcentaje máximo de los días de vacaciones anuales que la empresa "
            "puede fijar unilateralmente (sin pacto individual) según el convenio. "
            "Por defecto 50% (ET art. 38), revisar el valor exacto del convenio aplicable."
        ),
    )

    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Convenio colectivo"
        verbose_name_plural = "Convenios colectivos"
        ordering = ["-anio_vigencia"]

    def __str__(self):
        return f"{self.nombre} ({self.anio_vigencia})"


class CategoriaConvenio(models.Model):
    """
    Categoría profesional dentro de un convenio (Oficial 1ª, Peón, etc.).
    Permite particularizar horas anuales/salario por categoría si el
    convenio lo establece así.
    """
    convenio = models.ForeignKey(
        ConvenioColectivo, on_delete=models.CASCADE, related_name="categorias"
    )
    nombre = models.CharField(max_length=100)
    grupo_profesional = models.CharField(max_length=100, blank=True)

    horas_anuales = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        help_text="Si difiere del valor general del convenio para esta categoría",
    )
    salario_base_mensual = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True
    )

    class Meta:
        verbose_name = "Categoría de convenio"
        verbose_name_plural = "Categorías de convenio"
        unique_together = ("convenio", "nombre")
        ordering = ["convenio", "nombre"]

    def __str__(self):
        return f"{self.nombre} - {self.convenio.nombre}"


class ResumenHorasAnual(models.Model):
    """
    Resumen calculado (vía tarea Celery periódica) de horas trabajadas,
    extra, ausencias y vacaciones por usuario y año natural.
    """
    perfil = models.ForeignKey(
        "usuarios.PerfilUsuario", on_delete=models.CASCADE, related_name="resumenes_horas"
    )
    anio = models.PositiveIntegerField()

    horas_convenio_asignadas = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    horas_trabajadas = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    horas_extra = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    horas_ausencia_justificada = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    horas_vacaciones_disfrutadas = models.DecimalField(max_digits=7, decimal_places=2, default=0)

    ultima_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Resumen anual de horas"
        verbose_name_plural = "Resúmenes anuales de horas"
        unique_together = ("perfil", "anio")
        ordering = ["-anio", "perfil"]

    def __str__(self):
        return f"{self.perfil} - {self.anio}"

    @property
    def diferencia_horas(self):
        """
        Positivo = horas de más sobre lo asignado por convenio.
        Negativo = horas por debajo de lo asignado.
        """
        return self.horas_trabajadas - self.horas_convenio_asignadas


class DiaFestivo(models.Model):
    """
    Día festivo de empresa para un año concreto (nacional, autonómico,
    local o propio de la empresa). Se usa para no contar esos días
    como laborables al calcular descansos, congelación de horas en
    bloqueos, etc., y se revisa cada año en el wizard anual.
    """

    class Tipo(models.TextChoices):
        NACIONAL = "nacional", "Nacional"
        AUTONOMICO = "autonomico", "Autonómico"
        LOCAL = "local", "Local"
        EMPRESA = "empresa", "Propio de empresa"

    fecha = models.DateField()
    nombre = models.CharField(max_length=150)
    tipo = models.CharField(max_length=15, choices=Tipo.choices, default=Tipo.NACIONAL)

    class Meta:
        verbose_name = "Día festivo"
        verbose_name_plural = "Días festivos"
        unique_together = ("fecha", "nombre")
        ordering = ["fecha"]

    def __str__(self):
        return f"{self.fecha} - {self.nombre}"


class ConfiguracionAnual(models.Model):
    """
    Marca que el wizard de configuración (convenio vigente + festivos)
    se ha completado para un año natural concreto. Se usa para saber
    si hay que mostrar el wizard al entrar al sistema (primera vez, o
    al empezar un año nuevo que aún no se ha configurado).
    """
    anio = models.PositiveIntegerField(unique=True)
    convenio = models.ForeignKey(
        ConvenioColectivo, on_delete=models.SET_NULL, null=True, blank=True, related_name="configuraciones_anuales"
    )
    completado = models.BooleanField(default=False)
    completado_por = models.ForeignKey(
        "usuarios.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    completado_en = models.DateTimeField(null=True, blank=True)
    notas = models.TextField(blank=True)

    class Meta:
        verbose_name = "Configuración anual"
        verbose_name_plural = "Configuraciones anuales"
        ordering = ["-anio"]

    def __str__(self):
        return f"Configuración {self.anio} ({'completada' if self.completado else 'pendiente'})"
