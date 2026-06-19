from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .models import CredencialGoogleCalendar

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]


def construir_flujo_oauth(state=None):
    """
    Construye el objeto Flow de OAuth2 a partir de las credenciales
    configuradas en settings (variables GOOGLE_OAUTH_*).
    """
    client_config = {
        "web": {
            "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.GOOGLE_OAUTH_REDIRECT_URI],
        }
    }
    return Flow.from_client_config(
        client_config,
        scopes=SCOPES,
        state=state,
        redirect_uri=settings.GOOGLE_OAUTH_REDIRECT_URI,
    )


def obtener_url_autorizacion(state):
    """
    Devuelve la URL a la que el frontend debe redirigir al usuario para
    que autorice el acceso a su Google Calendar.
    """
    flujo = construir_flujo_oauth(state=state)
    url, _ = flujo.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    return url


def intercambiar_codigo_por_credenciales(code):
    """
    Intercambia el código de autorización recibido en el callback por
    los tokens de acceso/refresco. Devuelve un objeto Credentials de
    google-auth.
    """
    flujo = construir_flujo_oauth()
    flujo.fetch_token(code=code)
    return flujo.credentials


def guardar_credenciales(user, credentials, calendar_id="primary"):
    """
    Crea o actualiza la CredencialGoogleCalendar de un usuario a partir
    de un objeto Credentials de google-auth.
    """
    expiry = credentials.expiry
    if expiry and timezone.is_naive(expiry):
        expiry = timezone.make_aware(expiry, timezone.utc)

    credencial, _ = CredencialGoogleCalendar.objects.update_or_create(
        user=user,
        defaults={
            "access_token": credentials.token,
            "refresh_token": credentials.refresh_token or "",
            "token_expiry": expiry or timezone.now(),
            "scope": " ".join(credentials.scopes or SCOPES),
            "calendar_id": calendar_id,
            "sincronizacion_activa": True,
        },
    )
    return credencial


def _credentials_desde_modelo(credencial: CredencialGoogleCalendar) -> Credentials:
    return Credentials(
        token=credencial.access_token,
        refresh_token=credencial.refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.GOOGLE_OAUTH_CLIENT_ID,
        client_secret=settings.GOOGLE_OAUTH_CLIENT_SECRET,
        scopes=SCOPES,
    )


def _obtener_servicio(credencial: CredencialGoogleCalendar):
    """
    Construye el cliente de la API de Google Calendar para un usuario,
    refrescando el access_token si ha caducado y persistiendo el nuevo
    token en BBDD.
    """
    credentials = _credentials_desde_modelo(credencial)

    if not credentials.valid:
        credentials.refresh(Request())
        credencial.access_token = credentials.token
        expiry = credentials.expiry
        if expiry and timezone.is_naive(expiry):
            expiry = timezone.make_aware(expiry, timezone.utc)
        credencial.token_expiry = expiry or timezone.now()
        credencial.save(update_fields=["access_token", "token_expiry", "actualizado_en"])

    return build("calendar", "v3", credentials=credentials, cache_discovery=False)


def _evento_a_google(evento):
    """
    Convierte un EventoTrabajo en el formato esperado por la API de
    Google Calendar.
    """
    descripcion_partes = [evento.descripcion or ""]
    if evento.ubicacion:
        descripcion_partes.append(f"Ubicación: {evento.ubicacion}")

    asignaciones = evento.asignaciones.select_related("perfil").all()
    if asignaciones:
        nombres = ", ".join(str(a.perfil) for a in asignaciones)
        descripcion_partes.append(f"Personal asignado: {nombres}")

    return {
        "summary": evento.titulo,
        "description": "\n".join(p for p in descripcion_partes if p),
        "location": evento.ubicacion,
        "start": {
            "dateTime": evento.fecha_inicio.isoformat(),
            "timeZone": str(timezone.get_current_timezone()),
        },
        "end": {
            "dateTime": evento.fecha_fin.isoformat(),
            "timeZone": str(timezone.get_current_timezone()),
        },
    }


def crear_o_actualizar_evento_google(credencial: CredencialGoogleCalendar, evento):
    """
    Crea el evento en Google Calendar si `evento.google_calendar_event_id`
    está vacío, o lo actualiza si ya existe. Devuelve el event_id de
    Google. Si el evento remoto fue borrado manualmente (404), se
    recrea.
    """
    servicio = _obtener_servicio(credencial)
    cuerpo = _evento_a_google(evento)

    if evento.google_calendar_event_id:
        try:
            resultado = servicio.events().update(
                calendarId=credencial.calendar_id,
                eventId=evento.google_calendar_event_id,
                body=cuerpo,
            ).execute()
            return resultado["id"]
        except HttpError as exc:
            if exc.resp.status != 404:
                raise
            # El evento fue borrado en Google: lo recreamos a continuación

    resultado = servicio.events().insert(
        calendarId=credencial.calendar_id, body=cuerpo
    ).execute()
    return resultado["id"]


def eliminar_evento_google(credencial: CredencialGoogleCalendar, google_event_id):
    """
    Elimina un evento de Google Calendar. Ignora errores 404/410 (ya no
    existe en Google).
    """
    if not google_event_id:
        return

    servicio = _obtener_servicio(credencial)
    try:
        servicio.events().delete(
            calendarId=credencial.calendar_id, eventId=google_event_id
        ).execute()
    except HttpError as exc:
        if exc.resp.status not in (404, 410):
            raise


def listar_eventos_google(credencial: CredencialGoogleCalendar, desde=None, hasta=None):
    """
    Lista eventos del calendario de Google entre dos fechas (por
    defecto, desde ahora hasta dentro de 90 días). Usado por la tarea
    de sincronización para detectar cambios hechos directamente en
    Google Calendar.
    """
    servicio = _obtener_servicio(credencial)

    desde = desde or timezone.now()
    hasta = hasta or (desde + timedelta(days=90))

    resultado = servicio.events().list(
        calendarId=credencial.calendar_id,
        timeMin=desde.isoformat(),
        timeMax=hasta.isoformat(),
        singleEvents=True,
        orderBy="startTime",
    ).execute()

    return resultado.get("items", [])
