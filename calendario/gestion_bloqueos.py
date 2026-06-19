from decimal import Decimal

from django.utils import timezone

from .models import AsignacionEvento, Irregularidad


def calcular_horas_a_congelar(perfil, fecha_inicio, fecha_fin):
    """
    Calcula cuántas horas se descuentan (congelan) de la bolsa anual de
    un trabajador al crear un bloqueo de calendario entre fecha_inicio
    y fecha_fin (inclusive). Usa las horas semanales de su contrato
    repartidas entre los días laborables de su patrón semanal
    (lunes-viernes, lunes-sábado o lunes-domingo), respetando así
    jornadas completas, medias, por horas o personalizadas.
    """
    dias = (fecha_fin - fecha_inicio).days + 1
    horas_diarias = (perfil.horas_semanales_contrato or Decimal("40")) / Decimal(
        perfil.dias_laborables_semana
    )
    return (horas_diarias * dias).quantize(Decimal("0.01"))


def congelar_horas_bloqueo(bloqueo):
    """
    Fija bloqueo.horas_congeladas en el momento de creación del
    bloqueo, y actualiza (incrementa) el ResumenHorasAnual del
    trabajador como horas ya descontadas, para que la bolsa anual
    refleje el descuento de inmediato aunque el bloqueo sea futuro.

    Si el bloqueo es global (perfil=None), no se congela nada a nivel
    individual aquí: se asume que afecta a todos por igual y se gestiona
    en el cálculo periódico de horas (Celery), no en este punto.

    Idempotente: si el bloqueo ya tiene horas congeladas (>0), no
    vuelve a calcularlas ni a sumarlas al resumen anual. Esto evita un
    doble descuento si la función se invoca más de una vez para el
    mismo bloqueo (p.ej. por error en código que la llama manualmente
    además de la señal automática post_save).
    """
    if bloqueo.perfil is None:
        return

    if bloqueo.horas_congeladas:
        return bloqueo.horas_congeladas

    horas = calcular_horas_a_congelar(bloqueo.perfil, bloqueo.fecha_inicio, bloqueo.fecha_fin)
    bloqueo.horas_congeladas = horas
    bloqueo.save(update_fields=["horas_congeladas"])

    from convenios.models import ResumenHorasAnual

    anio = bloqueo.fecha_inicio.year
    resumen, _ = ResumenHorasAnual.objects.get_or_create(
        perfil=bloqueo.perfil, anio=anio,
        defaults={"horas_convenio_asignadas": bloqueo.perfil.horas_anuales_convenio or 0},
    )
    resumen.horas_vacaciones_disfrutadas += horas
    resumen.save(update_fields=["horas_vacaciones_disfrutadas"])

    return horas


    return horas


def verificar_descanso_bloqueo(bloqueo):
    """
    Al llegar (o pasar) la fecha de un bloqueo individual, comprueba si
    se ha respetado el descanso mínimo legal entre jornadas (12h, ver
    ConvenioColectivo.descanso_minimo_entre_jornadas_horas) y el
    descanso semanal mínimo (1,5 días) alrededor del periodo bloqueado.

    Si NO se respeta:
      - El bloqueo se marca con descanso_respetado=False.
      - NO se descuentan horas adicionales de la bolsa (las
        horas_congeladas ya fijadas en su momento se mantienen igual).
      - Se crea una Irregularidad de tipo BLOQUEO_NO_RESPETADO para que
        administración la vea, y será administración quien conceda el
        día de descanso compensatorio pertinente (vía una
        SolicitudAusencia de tipo descanso_compensatorio), no un
        descuento automático de horas.

    Esta función está pensada para ejecutarse periódicamente (tarea
    Celery diaria) sobre bloqueos cuya fecha_fin ya ha pasado y que aún
    no han sido verificados.
    """
    if bloqueo.perfil is None:
        return True

    from convenios.models import ConvenioColectivo

    convenio = ConvenioColectivo.objects.filter(activo=True).order_by("-anio_vigencia").first()
    descanso_minimo_horas = convenio.descanso_minimo_entre_jornadas_horas if convenio else 12

    asignacion_anterior = (
        AsignacionEvento.objects.filter(
            perfil=bloqueo.perfil,
            fecha_fin__lte=timezone.make_aware(
                timezone.datetime.combine(bloqueo.fecha_inicio, timezone.datetime.min.time())
            ),
        )
        .order_by("-fecha_fin")
        .first()
    )
    asignacion_posterior = (
        AsignacionEvento.objects.filter(
            perfil=bloqueo.perfil,
            fecha_inicio__gte=timezone.make_aware(
                timezone.datetime.combine(bloqueo.fecha_fin, timezone.datetime.max.time())
            ),
        )
        .order_by("fecha_inicio")
        .first()
    )

    descanso_respetado = True
    detalle_incumplimiento = []

    if asignacion_anterior and asignacion_posterior:
        descanso_real = asignacion_posterior.fecha_inicio - asignacion_anterior.fecha_fin
        horas_descanso_real = descanso_real.total_seconds() / 3600

        dias_bloqueo = (bloqueo.fecha_fin - bloqueo.fecha_inicio).days + 1
        descanso_semanal_minimo_dias = 1.5

        if dias_bloqueo < descanso_semanal_minimo_dias and horas_descanso_real < descanso_minimo_horas:
            descanso_respetado = False
            detalle_incumplimiento.append(
                f"Descanso real de {horas_descanso_real:.1f}h, "
                f"inferior al mínimo legal de {descanso_minimo_horas}h"
            )

    bloqueo.descanso_respetado = descanso_respetado
    bloqueo.save(update_fields=["descanso_respetado"])

    if not descanso_respetado:
        Irregularidad.objects.create(
            tipo=Irregularidad.Tipo.BLOQUEO_NO_RESPETADO,
            gravedad=Irregularidad.Gravedad.ALTA,
            perfil=bloqueo.perfil,
            bloqueo=bloqueo,
            descripcion=(
                f"El bloqueo del {bloqueo.fecha_inicio} al {bloqueo.fecha_fin} no respetó "
                f"el descanso legal. {' '.join(detalle_incumplimiento)} "
                "No se han descontado horas adicionales; debe concederse un día de "
                "descanso compensatorio."
            ),
        )

    return descanso_respetado
