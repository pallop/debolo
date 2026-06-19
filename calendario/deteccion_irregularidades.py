from .models import Irregularidad, RolHabilitado


def detectar_irregularidades_asignacion(asignacion):
    """
    Comprueba, en el momento de crear una AsignacionEvento, posibles
    irregularidades a registrar (no a bloquear):

      - Asignación a un rol para el que el trabajador no consta
        habilitado (puede ser intencional por necesidad de servicio,
        pero debe quedar visible para administración).
      - Descanso mínimo entre jornadas incumplido respecto a la
        asignación inmediatamente anterior o posterior del mismo
        trabajador.

    No lanza excepciones: el registro de la irregularidad nunca debe
    impedir guardar la asignación.
    """
    if asignacion.rol_id and not RolHabilitado.objects.filter(
        perfil=asignacion.perfil, rol_id=asignacion.rol_id
    ).exists():
        Irregularidad.objects.create(
            tipo=Irregularidad.Tipo.ASIGNACION_SIN_ROL_HABILITADO,
            gravedad=Irregularidad.Gravedad.BAJA,
            perfil=asignacion.perfil,
            evento=asignacion.evento,
            descripcion=(
                f"{asignacion.perfil} ha sido asignado al rol '{asignacion.rol}' "
                f"en el evento '{asignacion.evento.titulo}' sin constar habilitado para ese rol."
            ),
        )

    _detectar_descanso_insuficiente(asignacion)


def _detectar_descanso_insuficiente(asignacion):
    from convenios.models import ConvenioColectivo
    from .models import AsignacionEvento

    convenio = ConvenioColectivo.objects.filter(activo=True).order_by("-anio_vigencia").first()
    descanso_minimo_horas = convenio.descanso_minimo_entre_jornadas_horas if convenio else 12

    anterior = (
        AsignacionEvento.objects.filter(
            perfil=asignacion.perfil, fecha_fin__lte=asignacion.fecha_inicio
        )
        .exclude(pk=asignacion.pk)
        .order_by("-fecha_fin")
        .first()
    )
    if anterior:
        horas_descanso = (asignacion.fecha_inicio - anterior.fecha_fin).total_seconds() / 3600
        if horas_descanso < descanso_minimo_horas:
            Irregularidad.objects.create(
                tipo=Irregularidad.Tipo.DESCANSO_ENTRE_JORNADAS,
                gravedad=Irregularidad.Gravedad.ALTA,
                perfil=asignacion.perfil,
                evento=asignacion.evento,
                descripcion=(
                    f"Solo {horas_descanso:.1f}h de descanso entre el evento "
                    f"'{anterior.evento.titulo}' y '{asignacion.evento.titulo}' "
                    f"(mínimo legal: {descanso_minimo_horas}h)."
                ),
            )

    posterior = (
        AsignacionEvento.objects.filter(
            perfil=asignacion.perfil, fecha_inicio__gte=asignacion.fecha_fin
        )
        .exclude(pk=asignacion.pk)
        .order_by("fecha_inicio")
        .first()
    )
    if posterior:
        horas_descanso = (posterior.fecha_inicio - asignacion.fecha_fin).total_seconds() / 3600
        if horas_descanso < descanso_minimo_horas:
            Irregularidad.objects.create(
                tipo=Irregularidad.Tipo.DESCANSO_ENTRE_JORNADAS,
                gravedad=Irregularidad.Gravedad.ALTA,
                perfil=asignacion.perfil,
                evento=posterior.evento,
                descripcion=(
                    f"Solo {horas_descanso:.1f}h de descanso entre el evento "
                    f"'{asignacion.evento.titulo}' y '{posterior.evento.titulo}' "
                    f"(mínimo legal: {descanso_minimo_horas}h)."
                ),
            )


def detectar_exceso_horas_extra(resumen_horas):
    """
    Comprueba si un ResumenHorasAnual supera el límite legal de horas
    extra anuales (80h, art. 35 ET, configurable por convenio) y, si es
    así, crea una Irregularidad si no existe ya una para ese
    perfil/año sin resolver.
    """
    from convenios.models import ConvenioColectivo

    convenio = ConvenioColectivo.objects.filter(activo=True).order_by("-anio_vigencia").first()
    limite_horas_extra = convenio.horas_extra_max_anuales if convenio else 80

    if resumen_horas.horas_extra <= limite_horas_extra:
        return

    ya_existe = Irregularidad.objects.filter(
        tipo=Irregularidad.Tipo.EXCESO_HORAS_EXTRA,
        perfil=resumen_horas.perfil,
        resuelta=False,
        detectada_en__year=resumen_horas.anio,
    ).exists()
    if ya_existe:
        return

    Irregularidad.objects.create(
        tipo=Irregularidad.Tipo.EXCESO_HORAS_EXTRA,
        gravedad=Irregularidad.Gravedad.ALTA,
        perfil=resumen_horas.perfil,
        descripcion=(
            f"{resumen_horas.perfil} acumula {resumen_horas.horas_extra}h extra en "
            f"{resumen_horas.anio}, superando el límite legal de {limite_horas_extra}h/año."
        ),
    )
