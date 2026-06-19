from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from core.models import Notificacion

from .deteccion_irregularidades import detectar_irregularidades_asignacion
from .gestion_bloqueos import congelar_horas_bloqueo
from .models import AsignacionEvento, BloqueoCalendario, EventoTrabajo


@receiver(post_save, sender=EventoTrabajo)
def sincronizar_fechas_asignaciones(sender, instance, **kwargs):
    """
    Si cambian las fechas de un EventoTrabajo, propaga el cambio a las
    columnas desnormalizadas fecha_inicio/fecha_fin de sus
    AsignacionEvento, para que el constraint EXCLUDE de PostgreSQL siga
    reflejando las fechas correctas.
    """
    AsignacionEvento.objects.filter(evento=instance).exclude(
        fecha_inicio=instance.fecha_inicio, fecha_fin=instance.fecha_fin
    ).update(fecha_inicio=instance.fecha_inicio, fecha_fin=instance.fecha_fin)


@receiver(post_save, sender=EventoTrabajo)
def sincronizar_evento_con_google(sender, instance, created, **kwargs):
    """
    Tras crear o actualizar un EventoTrabajo, dispara de forma
    asincrona (Celery) la sincronizacion con los Google Calendar
    conectados. Si Celery/Redis no esta disponible (p.ej. en tests),
    el error se ignora silenciosamente para no romper la operacion
    principal.
    """
    from .tasks import sincronizar_evento_google_calendar

    try:
        sincronizar_evento_google_calendar.delay(instance.pk)
    except Exception:
        pass


@receiver(post_delete, sender=EventoTrabajo)
def eliminar_evento_de_google(sender, instance, **kwargs):
    """
    Al borrar un EventoTrabajo que ya estaba sincronizado, elimina el
    evento correspondiente de los Google Calendar conectados.
    """
    from .tasks import eliminar_evento_google_calendar

    if instance.google_calendar_event_id:
        try:
            eliminar_evento_google_calendar.delay(instance.google_calendar_event_id)
        except Exception:
            pass


@receiver(post_save, sender=AsignacionEvento)
def notificar_y_detectar_irregularidades_asignacion(sender, instance, created, **kwargs):
    """
    Al crear una asignación: notifica al trabajador y comprueba
    posibles irregularidades (rol no habilitado, descanso insuficiente)
    sin bloquear la operación.
    """
    if not created:
        return

    Notificacion.objects.create(
        destinatario=instance.perfil.user,
        tipo=Notificacion.Tipo.ASIGNACION_EVENTO,
        mensaje=(
            f"Has sido asignado al evento '{instance.evento.titulo}'"
            f"{f' como {instance.rol}' if instance.rol_id else ''} "
            f"({instance.evento.fecha_inicio:%d/%m/%Y %H:%M})."
        ),
    )

    detectar_irregularidades_asignacion(instance)


@receiver(post_save, sender=BloqueoCalendario)
def congelar_horas_al_crear_bloqueo(sender, instance, created, **kwargs):
    """
    Al crear un bloqueo de calendario individual, congela de inmediato
    las horas correspondientes en la bolsa anual del trabajador.
    """
    if created and instance.perfil_id:
        congelar_horas_bloqueo(instance)
