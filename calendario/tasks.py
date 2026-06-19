import logging

from celery import shared_task
from django.utils import timezone

from . import google_calendar_client as gcal
from .models import CredencialGoogleCalendar, EventoTrabajo

logger = logging.getLogger(__name__)


@shared_task
def sincronizar_evento_google_calendar(evento_id):
    """
    Sincroniza un evento concreto con el Google Calendar de cada
    administrador/gestor que tenga la sincronización activa.

    Se ejecuta de forma asíncrona tras crear/actualizar un
    EventoTrabajo (ver señales en calendario/signals.py) para no
    bloquear la respuesta de la API ante posibles lentitudes de la API
    de Google.
    """
    try:
        evento = EventoTrabajo.objects.get(pk=evento_id)
    except EventoTrabajo.DoesNotExist:
        return

    credenciales = CredencialGoogleCalendar.objects.filter(sincronizacion_activa=True)

    for credencial in credenciales:
        try:
            google_id = gcal.crear_o_actualizar_evento_google(credencial, evento)
            if google_id != evento.google_calendar_event_id:
                evento.google_calendar_event_id = google_id
                evento.save(update_fields=["google_calendar_event_id"])

            credencial.ultima_sincronizacion = timezone.now()
            credencial.save(update_fields=["ultima_sincronizacion"])
        except Exception:
            logger.exception(
                "Error sincronizando evento %s con Google Calendar (usuario %s)",
                evento_id, credencial.user_id,
            )


@shared_task
def eliminar_evento_google_calendar(google_event_id):
    """
    Elimina un evento de todos los Google Calendar sincronizados.
    Se llama tras borrar un EventoTrabajo en la aplicación.
    """
    if not google_event_id:
        return

    credenciales = CredencialGoogleCalendar.objects.filter(sincronizacion_activa=True)
    for credencial in credenciales:
        try:
            gcal.eliminar_evento_google(credencial, google_event_id)
        except Exception:
            logger.exception(
                "Error eliminando evento de Google Calendar (usuario %s)", credencial.user_id
            )


@shared_task
def sincronizar_google_calendar():
    """
    Tarea periódica (cada 15 minutos, ver config/celery.py): sincroniza
    todos los eventos futuros con cada Google Calendar conectado. Sirve
    como red de seguridad ante sincronizaciones puntuales que hayan
    fallado.
    """
    eventos_futuros = EventoTrabajo.objects.filter(
        fecha_fin__gte=timezone.now(),
        fase__in=[EventoTrabajo.Fase.PLANIFICADO, EventoTrabajo.Fase.EN_CURSO],
    )

    credenciales = CredencialGoogleCalendar.objects.filter(sincronizacion_activa=True)
    if not credenciales.exists():
        return

    for evento in eventos_futuros:
        for credencial in credenciales:
            try:
                google_id = gcal.crear_o_actualizar_evento_google(credencial, evento)
                if google_id != evento.google_calendar_event_id:
                    evento.google_calendar_event_id = google_id
                    evento.save(update_fields=["google_calendar_event_id"])
            except Exception:
                logger.exception(
                    "Error en sincronización periódica del evento %s (usuario %s)",
                    evento.id, credencial.user_id,
                )

    for credencial in credenciales:
        credencial.ultima_sincronizacion = timezone.now()
        credencial.save(update_fields=["ultima_sincronizacion"])
