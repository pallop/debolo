from django.db.models import Count, Q
from django.utils import timezone

from convenios.models import ResumenHorasAnual
from usuarios.models import PerfilUsuario

from .models import AsignacionEvento, DisponibilidadNoLaboral, Irregularidad, RolHabilitado


def sugerir_personal_para_rol(evento, rol, excluir_perfiles_ids=None, max_resultados=5):
    """
    Sugiere trabajadores para cubrir `rol` en `evento`, ordenados por
    puntuación. La puntuación combina:

      - Horas de menos sobre convenio (a mayor déficit, más prioridad,
        para repartir la carga de forma equitativa).
      - Estar habilitado para el rol (obligatorio para puntuar > 0;
        si nadie habilitado está disponible, se devuelven igualmente
        los candidatos no solapados como último recurso, marcados en
        el motivo).
      - Disponibilidad real: sin solapamiento de eventos, sin
        DisponibilidadNoLaboral declarada, sin bloqueo de calendario.
      - Penalización si el trabajador ha acumulado irregularidades
        recientes (últimos 90 días), para no concentrar siempre la
        carga sobre quien ya tuvo problemas de descanso/exceso de horas.

    Devuelve una lista de dicts listos para SugerenciaPersonalSerializer.
    """
    excluir_perfiles_ids = set(excluir_perfiles_ids or [])

    ya_asignados_ids = set(
        AsignacionEvento.objects.filter(evento=evento).values_list("perfil_id", flat=True)
    )
    excluir_perfiles_ids |= ya_asignados_ids

    candidatos_base = PerfilUsuario.objects.filter(bloqueado=False).exclude(
        id__in=excluir_perfiles_ids
    )

    habilitados_ids = set(
        RolHabilitado.objects.filter(rol=rol).values_list("perfil_id", flat=True)
    )

    hace_90_dias = timezone.now() - timezone.timedelta(days=90)
    irregularidades_por_perfil = {
        fila["perfil_id"]: fila["total"]
        for fila in (
            Irregularidad.objects.filter(detectada_en__gte=hace_90_dias)
            .values("perfil_id")
            .annotate(total=Count("id"))
        )
    }

    resultados = []

    for perfil in candidatos_base:
        disponible, motivo_no_disponible = _esta_disponible(perfil, evento)

        habilitado = perfil.id in habilitados_ids
        nivel = None
        if habilitado:
            nivel = RolHabilitado.objects.filter(perfil=perfil, rol=rol).values_list(
                "nivel", flat=True
            ).first()

        resumen_actual = (
            ResumenHorasAnual.objects.filter(perfil=perfil, anio=timezone.now().year).first()
        )
        diferencia_horas = resumen_actual.diferencia_horas if resumen_actual else None

        irregularidades_recientes = irregularidades_por_perfil.get(perfil.id, 0)

        puntuacion = _calcular_puntuacion(
            habilitado=habilitado,
            nivel=nivel,
            diferencia_horas=diferencia_horas,
            irregularidades_recientes=irregularidades_recientes,
            disponible=disponible,
        )

        motivo = _construir_motivo(
            habilitado, nivel, diferencia_horas, irregularidades_recientes,
            disponible, motivo_no_disponible,
        )

        resultados.append({
            "perfil": perfil.id,
            "nombre": str(perfil),
            "rol_nivel": nivel,
            "diferencia_horas": diferencia_horas,
            "irregularidades_recientes": irregularidades_recientes,
            "disponible": disponible,
            "puntuacion": puntuacion,
            "motivo": motivo,
        })

    resultados.sort(key=lambda r: r["puntuacion"], reverse=True)
    return resultados[:max_resultados]


def _esta_disponible(perfil, evento):
    """
    Comprueba si el perfil está libre para el evento: sin asignación
    solapada, sin no-disponibilidad declarada, sin bloqueo de
    calendario (global o personal) que cubra esas fechas.
    """
    from .models import BloqueoCalendario

    solapa_asignacion = AsignacionEvento.objects.filter(
        perfil=perfil,
        fecha_inicio__lt=evento.fecha_fin,
        fecha_fin__gt=evento.fecha_inicio,
    ).exists()
    if solapa_asignacion:
        return False, "ya tiene un evento asignado en esas fechas"

    solapa_no_disponibilidad = DisponibilidadNoLaboral.objects.filter(
        perfil=perfil,
        fecha_inicio__lt=evento.fecha_fin,
        fecha_fin__gt=evento.fecha_inicio,
    ).exists()
    if solapa_no_disponibilidad:
        return False, "se ha declarado no disponible en esas fechas"

    fecha_inicio_date = evento.fecha_inicio.date()
    fecha_fin_date = evento.fecha_fin.date()
    solapa_bloqueo = BloqueoCalendario.objects.filter(
        Q(perfil=perfil) | Q(perfil__isnull=True),
        fecha_inicio__lte=fecha_fin_date,
        fecha_fin__gte=fecha_inicio_date,
    ).exists()
    if solapa_bloqueo:
        return False, "tiene un bloqueo de calendario en esas fechas"

    return True, None


def _calcular_puntuacion(habilitado, nivel, diferencia_horas, irregularidades_recientes, disponible):
    if not disponible:
        return -1000.0

    puntuacion = 0.0

    if habilitado:
        puntuacion += 100.0
        puntuacion += (nivel or 1) * 5.0
    else:
        # Candidato de último recurso: posible pero muy penalizado
        puntuacion -= 50.0

    if diferencia_horas is not None:
        # A más déficit de horas (negativo), más prioridad para que
        # se le asignen eventos y se reparta la carga equitativamente.
        puntuacion += float(-diferencia_horas) * 0.5

    puntuacion -= irregularidades_recientes * 15.0

    return puntuacion


def _construir_motivo(habilitado, nivel, diferencia_horas, irregularidades_recientes, disponible, motivo_no_disponible):
    if not disponible:
        return f"No disponible: {motivo_no_disponible}."

    partes = []
    if habilitado:
        partes.append(f"habilitado para el rol (nivel {nivel or 1})")
    else:
        partes.append("no consta habilitado para este rol (sugerencia de último recurso)")

    if diferencia_horas is not None:
        if diferencia_horas < 0:
            partes.append(f"tiene {abs(diferencia_horas)} h de menos sobre convenio este año")
        elif diferencia_horas > 0:
            partes.append(f"tiene {diferencia_horas} h de más sobre convenio este año")

    if irregularidades_recientes:
        partes.append(f"{irregularidades_recientes} irregularidad(es) en los últimos 90 días")

    return "; ".join(partes).capitalize() + "."
