from django.core.exceptions import ValidationError
from django.utils import timezone

from convenios.models import ConvenioColectivo


class LimiteVacacionesExcedidoError(Exception):
    """
    Se lanza cuando, al fijar vacaciones en bloque, uno o más
    trabajadores superarían el límite legal de días que la empresa
    puede imponer unilateralmente. Conserva la lista estructurada de
    qué trabajador y por qué, para que la vista pueda devolverla tal
    cual al frontend.
    """
    def __init__(self, errores):
        self.errores = errores
        super().__init__("Límite de vacaciones fijadas por la empresa excedido para uno o más trabajadores.")


def _dias_vacaciones_anuales_del_perfil(perfil, convenio):
    """
    Días de vacaciones anuales aplicables al perfil: los del convenio,
    salvo que el propio convenio (a través de la categoría) indique
    otra cosa. De momento se usa el valor general del convenio; si en
    el futuro se necesita prorratear por antigüedad/jornada parcial,
    este es el punto único donde ajustarlo.
    """
    return convenio.dias_vacaciones_anuales if convenio else 30


def _dias_ya_fijados_por_empresa_en_anio(perfil, anio, excluir_solicitud_id=None):
    """
    Suma de días de vacaciones que la empresa ya ha fijado
    unilateralmente (fijada_por_empresa=True) para ese trabajador en
    el año natural, contando solo solicitudes no denegadas/canceladas.
    """
    from .models import SolicitudAusencia

    qs = SolicitudAusencia.objects.filter(
        perfil=perfil,
        tipo=SolicitudAusencia.Tipo.VACACIONES,
        fijada_por_empresa=True,
        fecha_inicio__year=anio,
    ).exclude(estado__in=[SolicitudAusencia.Estado.DENEGADO, SolicitudAusencia.Estado.CANCELADO])

    if excluir_solicitud_id:
        qs = qs.exclude(pk=excluir_solicitud_id)

    total = 0
    for solicitud in qs:
        total += (solicitud.fecha_fin - solicitud.fecha_inicio).days + 1
    return total


def validar_limite_vacaciones_empresa(perfil, fecha_inicio, fecha_fin, excluir_solicitud_id=None):
    """
    Comprueba que fijar vacaciones de `perfil` entre fecha_inicio y
    fecha_fin no supere el porcentaje máximo de días que la empresa
    puede imponer unilateralmente según el convenio activo (por
    defecto 50%, ET art. 38; el valor exacto se configura en
    ConvenioColectivo.porcentaje_max_vacaciones_fijadas_empresa).

    Lanza ValidationError si se supera el límite. No comprueba nada
    si las vacaciones no las fija la empresa (ese límite no aplica a
    las solicitadas por el propio trabajador).
    """
    convenio = ConvenioColectivo.objects.filter(activo=True).order_by("-anio_vigencia").first()
    dias_anuales = _dias_vacaciones_anuales_del_perfil(perfil, convenio)
    porcentaje_max = convenio.porcentaje_max_vacaciones_fijadas_empresa if convenio else 50

    dias_maximos_empresa = (dias_anuales * porcentaje_max) / 100

    anio = fecha_inicio.year
    dias_solicitados = (fecha_fin - fecha_inicio).days + 1
    dias_ya_fijados = _dias_ya_fijados_por_empresa_en_anio(perfil, anio, excluir_solicitud_id)

    total_tras_esta = dias_ya_fijados + dias_solicitados

    if total_tras_esta > dias_maximos_empresa:
        disponibles = max(dias_maximos_empresa - dias_ya_fijados, 0)
        raise ValidationError(
            f"{perfil} ya tiene {dias_ya_fijados} día(s) de vacaciones fijados por la "
            f"empresa en {anio}. El convenio permite fijar como máximo el {porcentaje_max}% "
            f"de los {dias_anuales} días anuales ({dias_maximos_empresa:.0f} días). "
            f"Solo quedan {disponibles:.0f} día(s) disponibles para fijar unilateralmente; "
            f"el resto debe pactarse con el trabajador."
        )


def asignar_vacaciones_en_bloque(perfiles, fecha_inicio, fecha_fin, usuario, motivo="", fijada_por_empresa=True):
    """
    Crea una SolicitudAusencia de tipo vacaciones para cada perfil de
    `perfiles` (uso típico: enviar a toda la plantilla o a un grupo de
    golpe). Valida el límite legal ANTES de crear nada: si cualquier
    trabajador supera el límite al fijarlo la empresa, se bloquea toda
    la operación (no se crea ninguna solicitud) para que se ajusten
    las fechas y se reintente.

    Devuelve la lista de SolicitudAusencia creadas (ya aprobadas, ya
    que al fijarlas la empresa no tiene sentido un flujo de
    aprobación/denegación sobre uno mismo).
    """
    from .models import BloqueoCalendario, SolicitudAusencia

    errores = []
    if fijada_por_empresa:
        for perfil in perfiles:
            try:
                validar_limite_vacaciones_empresa(perfil, fecha_inicio, fecha_fin)
            except ValidationError as exc:
                errores.append({"perfil": perfil.id, "nombre": str(perfil), "error": str(exc.message)})

    if errores:
        raise LimiteVacacionesExcedidoError(errores)

    creadas = []
    for perfil in perfiles:
        solicitud = SolicitudAusencia.objects.create(
            perfil=perfil,
            tipo=SolicitudAusencia.Tipo.VACACIONES,
            estado=SolicitudAusencia.Estado.APROBADO,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            fijada_por_empresa=fijada_por_empresa,
            motivo_solicitud=motivo,
            resuelto_por=usuario,
            fecha_resolucion=timezone.now(),
        )
        creadas.append(solicitud)

        BloqueoCalendario.objects.create(
            perfil=perfil,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            motivo="Vacaciones fijadas por la empresa" if fijada_por_empresa else "Vacaciones",
            creado_por=usuario,
        )

    return creadas
