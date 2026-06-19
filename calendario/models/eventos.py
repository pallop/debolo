from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class RolProduccion(models.Model):
    """
    Rol de producción audiovisual configurable por administración
    (cámara, sonido, montaje, iluminación, dirección, encargado de
    evento, etc.). Sustituye al antiguo campo de texto libre
    `rol_en_evento`.
    """
    nombre = models.CharField(max_length=100, unique=True)
    descripcion = models.CharField(max_length=255, blank=True)
    es_encargado_evento = models.BooleanField(
        default=False,
        help_text=(
            "Marca los roles que actúan como responsable/jefe técnico del "
            "evento (pueden cambiar de fase, aprobar entregas, etc.)"
        ),
    )
    activo = models.BooleanField(default=True)
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "Rol de producción"
        verbose_name_plural = "Roles de producción"
        ordering = ["orden", "nombre"]

    def __str__(self):
        return self.nombre


class RolHabilitado(models.Model):
    """
    Indica qué roles de producción puede desempeñar un trabajador.
    El motor de sugerencia de personal solo propone perfiles habilitados
    para el rol que se busca cubrir.
    """
    perfil = models.ForeignKey(
        "usuarios.PerfilUsuario", on_delete=models.CASCADE, related_name="roles_habilitados"
    )
    rol = models.ForeignKey(
        RolProduccion, on_delete=models.CASCADE, related_name="trabajadores_habilitados"
    )
    nivel = models.PositiveSmallIntegerField(
        default=1,
        help_text="1 = básico, 2 = competente, 3 = experto (uso opcional para priorizar sugerencias)",
    )

    class Meta:
        verbose_name = "Rol habilitado"
        verbose_name_plural = "Roles habilitados"
        unique_together = ("perfil", "rol")
        ordering = ["perfil", "rol"]

    def __str__(self):
        return f"{self.perfil} puede hacer de {self.rol}"


class DisponibilidadNoLaboral(models.Model):
    """
    Franja en la que un trabajador declara que NO está disponible
    (aparte de vacaciones/bajas ya gestionadas vía SolicitudAusencia).
    El motor de sugerencia de personal la tiene en cuenta para no
    proponer a alguien que se ha marcado como no disponible.
    """
    perfil = models.ForeignKey(
        "usuarios.PerfilUsuario", on_delete=models.CASCADE, related_name="no_disponibilidades"
    )
    fecha_inicio = models.DateTimeField()
    fecha_fin = models.DateTimeField()
    motivo = models.CharField(max_length=255, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "No disponibilidad declarada"
        verbose_name_plural = "No disponibilidades declaradas"
        ordering = ["fecha_inicio"]

    def __str__(self):
        return f"{self.perfil} no disponible {self.fecha_inicio} - {self.fecha_fin}"

    def clean(self):
        if self.fecha_fin <= self.fecha_inicio:
            raise ValidationError("La fecha de fin debe ser posterior a la fecha de inicio.")


class GeoZona(models.Model):
    """
    Zona geográfica (centro de trabajo, obra, etc.) usada para validar
    que un fichaje se realiza dentro del radio permitido.
    """
    nombre = models.CharField(max_length=150)
    latitud = models.DecimalField(max_digits=9, decimal_places=6)
    longitud = models.DecimalField(max_digits=9, decimal_places=6)
    radio_metros = models.PositiveIntegerField(default=200)
    activa = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Geozona"
        verbose_name_plural = "Geozonas"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Proyecto(models.Model):
    """
    Agrupación opcional de eventos bajo un proyecto/obra/cliente.
    """
    nombre = models.CharField(max_length=150)
    codigo = models.CharField(max_length=50, unique=True, blank=True)
    cliente = models.CharField(max_length=150, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Proyecto"
        verbose_name_plural = "Proyectos"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class EventoTrabajo(models.Model):
    """
    Evento de producción audiovisual planificable en el calendario.
    Avanza por fases (Fase) desde su planificación hasta facturación,
    y se sincroniza opcionalmente con Google Calendar.
    """

    class Fase(models.TextChoices):
        PLANIFICADO = "planificado", "Planificado"
        EN_CURSO = "en_curso", "En curso"
        TERMINADO = "terminado", "Terminado"
        PENDIENTE_ENTREGA = "pendiente_entrega", "Pendiente de entregar archivos"
        FACTURACION = "facturacion", "Facturación"
        CANCELADO = "cancelado", "Cancelado"

    # Transiciones de fase permitidas. CANCELADO es alcanzable desde
    # cualquier fase no terminal y no se incluye aquí por simplicidad
    # (se valida aparte en clean()/transicion_fase_permitida()).
    TRANSICIONES_PERMITIDAS = {
        Fase.PLANIFICADO: {Fase.EN_CURSO, Fase.CANCELADO},
        Fase.EN_CURSO: {Fase.TERMINADO, Fase.CANCELADO},
        Fase.TERMINADO: {Fase.PENDIENTE_ENTREGA, Fase.FACTURACION},
        Fase.PENDIENTE_ENTREGA: {Fase.FACTURACION, Fase.TERMINADO},
        Fase.FACTURACION: set(),
        Fase.CANCELADO: set(),
    }

    titulo = models.CharField(max_length=200)
    descripcion = models.TextField(blank=True)
    fecha_inicio = models.DateTimeField()
    fecha_fin = models.DateTimeField()

    ubicacion = models.CharField(max_length=255, blank=True)
    geozona = models.ForeignKey(
        GeoZona, on_delete=models.SET_NULL, null=True, blank=True, related_name="eventos"
    )
    proyecto = models.ForeignKey(
        Proyecto, on_delete=models.SET_NULL, null=True, blank=True, related_name="eventos"
    )

    fase = models.CharField(max_length=20, choices=Fase.choices, default=Fase.PLANIFICADO)

    encargado = models.ForeignKey(
        "usuarios.PerfilUsuario",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="eventos_a_cargo",
        help_text="Jefe técnico / responsable del evento, habitualmente con rol 'encargado de evento'",
    )

    presupuesto_estimado = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    importe_facturado = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )

    google_calendar_event_id = models.CharField(max_length=255, blank=True)

    es_plantilla = models.BooleanField(
        default=False,
        help_text="Marca este evento como plantilla reutilizable para eventos cíclicos/recurrentes",
    )
    clonado_desde = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="clones",
        help_text="Evento (o plantilla) del que se copió este al crearlo, si aplica",
    )

    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="eventos_creados",
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Evento de trabajo"
        verbose_name_plural = "Eventos de trabajo"
        ordering = ["fecha_inicio"]

    def __str__(self):
        return f"{self.titulo} ({self.fecha_inicio:%d/%m/%Y %H:%M})"

    def clean(self):
        if self.fecha_fin <= self.fecha_inicio:
            raise ValidationError("La fecha de fin debe ser posterior a la fecha de inicio.")

    def transicion_fase_permitida(self, fase_destino):
        """
        Indica si se puede pasar de la fase actual a `fase_destino`.
        CANCELADO está permitido desde cualquier fase salvo las
        terminales (FACTURACION, CANCELADO).
        """
        if fase_destino == self.Fase.CANCELADO:
            return self.fase not in (self.Fase.FACTURACION, self.Fase.CANCELADO)
        return fase_destino in self.TRANSICIONES_PERMITIDAS.get(self.fase, set())

    @property
    def es_encargado(self, perfil):
        return self.encargado_id == perfil.id


class HistorialFaseEvento(models.Model):
    """
    Traza cada cambio de fase de un evento: quién lo hizo, cuándo y
    desde/hacia qué fase. Complementa (no sustituye) al LogAuditoria
    general, con un modelo propio para poder mostrar fácilmente la
    línea temporal del evento en su ficha.
    """
    evento = models.ForeignKey(
        EventoTrabajo, on_delete=models.CASCADE, related_name="historial_fases"
    )
    fase_anterior = models.CharField(max_length=20, choices=EventoTrabajo.Fase.choices, blank=True)
    fase_nueva = models.CharField(max_length=20, choices=EventoTrabajo.Fase.choices)
    cambiado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    notas = models.CharField(max_length=255, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Cambio de fase de evento"
        verbose_name_plural = "Cambios de fase de evento"
        ordering = ["creado_en"]

    def __str__(self):
        return f"{self.evento}: {self.fase_anterior} -> {self.fase_nueva}"


class AsignacionEvento(models.Model):
    """
    Asignación de un trabajador a un evento. La restricción de no
    solapamiento se aplica a nivel de aplicación (clean/save) y se
    refuerza con un constraint EXCLUDE a nivel de PostgreSQL (ver
    migración 0003_asignacion_no_solape).

    Los campos `fecha_inicio`/`fecha_fin` se mantienen sincronizados
    automáticamente con los del evento asociado (en save()) para poder
    aplicar el constraint EXCLUDE de PostgreSQL, que no admite
    subconsultas. No deben editarse manualmente.
    """
    evento = models.ForeignKey(
        EventoTrabajo, on_delete=models.CASCADE, related_name="asignaciones"
    )
    perfil = models.ForeignKey(
        "usuarios.PerfilUsuario", on_delete=models.CASCADE, related_name="asignaciones"
    )
    rol = models.ForeignKey(
        RolProduccion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="asignaciones",
        help_text="Rol de producción que desempeña este trabajador en el evento",
    )
    confirmado = models.BooleanField(default=False)

    # Desnormalizado desde evento.fecha_inicio / evento.fecha_fin
    fecha_inicio = models.DateTimeField(editable=False)
    fecha_fin = models.DateTimeField(editable=False)

    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="asignaciones_creadas",
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Asignación a evento"
        verbose_name_plural = "Asignaciones a evento"
        unique_together = ("evento", "perfil")
        ordering = ["evento__fecha_inicio"]

    def __str__(self):
        return f"{self.perfil} -> {self.evento}"

    def save(self, *args, **kwargs):
        self.fecha_inicio = self.evento.fecha_inicio
        self.fecha_fin = self.evento.fecha_fin
        super().save(*args, **kwargs)

    def clean(self):
        """
        Valida que el perfil no tenga otra asignación con solapamiento
        de fechas. Esta validación cubre la lógica de negocio a nivel
        de aplicación; el constraint EXCLUDE de PostgreSQL actúa como
        red de seguridad adicional a nivel de BBDD.
        """
        solapadas = AsignacionEvento.objects.filter(
            perfil=self.perfil,
            evento__fecha_inicio__lt=self.evento.fecha_fin,
            evento__fecha_fin__gt=self.evento.fecha_inicio,
        ).exclude(pk=self.pk)

        if solapadas.exists():
            raise ValidationError(
                "Este trabajador ya tiene un evento asignado que se solapa "
                "con las fechas de este evento."
            )


class BloqueoCalendario(models.Model):
    """
    Días/periodos bloqueados por el administrador (cierre de empresa,
    días no laborables, vacaciones aprobadas convertidas en bloqueo,
    etc.). Puede ser global (perfil=None) o individual.

    Al crearse, `horas_congeladas` se calcula y queda fijado: ese tiempo
    se descuenta del cómputo de horas trabajadas del trabajador como si
    ya se hubiera disfrutado, independientemente de si llegado el día
    se cumplen o no los descansos legales. Si llegado el día el bloqueo
    no respeta el descanso mínimo entre jornadas o el descanso semanal,
    NO se descuentan horas adicionales: en su lugar se genera una
    Irregularidad y se exige al trabajador el día de descanso
    correspondiente (gestionado fuera de este modelo, vía una nueva
    SolicitudAusencia de tipo descanso_compensatorio creada por
    administración).
    """
    perfil = models.ForeignKey(
        "usuarios.PerfilUsuario",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="bloqueos_calendario",
        help_text="Vacío = bloqueo global para todos los usuarios",
    )
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    motivo = models.CharField(max_length=255)

    horas_congeladas = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        default=0,
        help_text="Horas descontadas de la bolsa anual del trabajador al crear este bloqueo, ya fijas",
    )
    descanso_respetado = models.BooleanField(
        default=True,
        help_text="False si, llegada la fecha, no se cumplió el descanso mínimo legal",
    )

    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Bloqueo de calendario"
        verbose_name_plural = "Bloqueos de calendario"
        ordering = ["fecha_inicio"]

    def __str__(self):
        destino = self.perfil if self.perfil else "Global"
        return f"{destino}: {self.fecha_inicio} - {self.fecha_fin}"


class SolicitudAusencia(models.Model):
    """
    Solicitud de ausencia (vacaciones, asuntos propios, baja médica, etc.)
    realizada por un trabajador y resuelta por un administrador/supervisor.
    """

    class Tipo(models.TextChoices):
        VACACIONES = "vacaciones", "Vacaciones"
        ASUNTOS_PROPIOS = "asuntos_propios", "Asuntos propios"
        BAJA_MEDICA = "baja_medica", "Baja médica"
        PERMISO_RETRIBUIDO = "permiso_retribuido", "Permiso retribuido"
        DESCANSO_COMPENSATORIO = "descanso_compensatorio", "Descanso compensatorio (incumplimiento de descanso legal)"
        OTRO = "otro", "Otro"

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        APROBADO = "aprobado", "Aprobado"
        DENEGADO = "denegado", "Denegado"
        CANCELADO = "cancelado", "Cancelado"

    perfil = models.ForeignKey(
        "usuarios.PerfilUsuario", on_delete=models.CASCADE, related_name="solicitudes_ausencia"
    )
    tipo = models.CharField(max_length=25, choices=Tipo.choices)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)

    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()

    fijada_por_empresa = models.BooleanField(
        default=False,
        help_text=(
            "True si los días los ha fijado administración unilateralmente (no a "
            "petición del trabajador). Solo en ese caso aplica el límite legal de "
            "porcentaje máximo de vacaciones impuestas por la empresa."
        ),
    )

    motivo_solicitud = models.TextField(blank=True)
    motivo_respuesta = models.TextField(
        blank=True, help_text="Obligatorio si el estado es 'denegado'"
    )

    resuelto_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="solicitudes_resueltas",
    )
    fecha_resolucion = models.DateTimeField(null=True, blank=True)

    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Solicitud de ausencia"
        verbose_name_plural = "Solicitudes de ausencia"
        ordering = ["-creado_en"]

    def __str__(self):
        return f"{self.perfil} - {self.get_tipo_display()} ({self.fecha_inicio} a {self.fecha_fin})"

    def clean(self):
        if self.fecha_fin < self.fecha_inicio:
            raise ValidationError("La fecha de fin no puede ser anterior a la de inicio.")
        if self.estado == self.Estado.DENEGADO and not self.motivo_respuesta:
            raise ValidationError(
                "Debe indicar un motivo al denegar una solicitud de ausencia."
            )


class DiaSolicitado(models.Model):
    """
    Días concretos (no necesariamente consecutivos) que componen una
    solicitud de ausencia, con opción de jornada parcial.
    """
    solicitud = models.ForeignKey(
        SolicitudAusencia, on_delete=models.CASCADE, related_name="dias"
    )
    fecha = models.DateField()
    jornada_completa = models.BooleanField(default=True)
    horas_solicitadas = models.DecimalField(
        max_digits=4, decimal_places=2, null=True, blank=True,
        help_text="Si jornada_completa=False, número de horas solicitadas ese día",
    )

    class Meta:
        verbose_name = "Día solicitado"
        verbose_name_plural = "Días solicitados"
        unique_together = ("solicitud", "fecha")
        ordering = ["fecha"]

    def __str__(self):
        return f"{self.solicitud} - {self.fecha}"


class Irregularidad(models.Model):
    """
    Registro de una irregularidad detectada por el sistema en torno a
    la asignación de personal, descansos u horas. Pensado para
    alimentar un panel administrativo de cumplimiento, no para bloquear
    operaciones (las asignaciones forzadas por necesidad siguen siendo
    posibles, pero quedan documentadas).
    """

    class Tipo(models.TextChoices):
        DESCANSO_ENTRE_JORNADAS = "descanso_entre_jornadas", "Descanso mínimo entre jornadas incumplido"
        DESCANSO_SEMANAL = "descanso_semanal", "Descanso semanal incumplido"
        EXCESO_HORAS_EXTRA = "exceso_horas_extra", "Exceso de horas extra anuales"
        SOLAPAMIENTO_FORZADO = "solapamiento_forzado", "Solapamiento de eventos forzado manualmente"
        BLOQUEO_NO_RESPETADO = "bloqueo_no_respetado", "Bloqueo de calendario no respetado"
        ASIGNACION_SIN_ROL_HABILITADO = "asignacion_sin_rol", "Asignación a un rol no habilitado"

    class Gravedad(models.TextChoices):
        BAJA = "baja", "Baja"
        MEDIA = "media", "Media"
        ALTA = "alta", "Alta"

    tipo = models.CharField(max_length=30, choices=Tipo.choices)
    gravedad = models.CharField(max_length=10, choices=Gravedad.choices, default=Gravedad.MEDIA)

    perfil = models.ForeignKey(
        "usuarios.PerfilUsuario",
        on_delete=models.CASCADE,
        related_name="irregularidades",
    )
    evento = models.ForeignKey(
        EventoTrabajo,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="irregularidades",
    )
    bloqueo = models.ForeignKey(
        BloqueoCalendario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="irregularidades",
    )

    descripcion = models.TextField()
    detectada_en = models.DateTimeField(auto_now_add=True)

    resuelta = models.BooleanField(default=False)
    resuelta_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="irregularidades_resueltas",
    )
    notas_resolucion = models.TextField(blank=True)
    fecha_resolucion = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Irregularidad"
        verbose_name_plural = "Irregularidades"
        ordering = ["-detectada_en"]

    def __str__(self):
        return f"{self.get_tipo_display()} - {self.perfil} ({self.detectada_en:%d/%m/%Y})"


class ChecklistItemEvento(models.Model):
    """
    Tarea de checklist asociada a un evento (p.ej. "confirmar
    transporte", "subir material al servidor", "enviar factura"). Al
    clonar un evento desde una plantilla, los items se copian con
    completado=False para empezar de cero, conservando el propio
    texto de la tarea como guía de lo que suele hacer falta.
    """
    evento = models.ForeignKey(
        EventoTrabajo, on_delete=models.CASCADE, related_name="checklist"
    )
    texto = models.CharField(max_length=255)
    completado = models.BooleanField(default=False)
    completado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    completado_en = models.DateTimeField(null=True, blank=True)
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "Ítem de checklist de evento"
        verbose_name_plural = "Ítems de checklist de evento"
        ordering = ["orden", "id"]

    def __str__(self):
        return f"{self.evento}: {self.texto}"


class MemoriaEvento(models.Model):
    """
    Memoria/post-mortem de un evento ya finalizado: qué pasó, qué
    funcionó, qué no, y cualquier nota a tener en cuenta para la
    próxima vez que se repita un evento similar. Pensado para
    eventos cíclicos: al usar este evento como plantilla, su memoria
    queda accesible como referencia rápida sin tener que recordar de
    memoria lo ocurrido.
    """
    evento = models.OneToOneField(
        EventoTrabajo, on_delete=models.CASCADE, related_name="memoria"
    )
    notas = models.TextField(
        help_text="Qué sucedió, incidencias, aprendizajes para la próxima edición"
    )
    valoracion = models.PositiveSmallIntegerField(
        null=True, blank=True,
        help_text="Valoración general del evento del 1 al 5, opcional",
    )

    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Memoria de evento"
        verbose_name_plural = "Memorias de evento"

    def __str__(self):
        return f"Memoria de {self.evento}"
