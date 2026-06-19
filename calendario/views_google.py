from django.conf import settings
from django.core.signing import BadSignature, TimestampSigner
from django.shortcuts import redirect
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.middleware import get_current_ip
from core.models import LogAuditoria
from core.permissions import EsAdminGestorOSupervisor

from . import google_calendar_client as gcal
from .models import CredencialGoogleCalendar, EventoTrabajo
from .serializers_google import CredencialGoogleCalendarSerializer

_signer = TimestampSigner(salt="google-calendar-oauth")


class GoogleCalendarConectarView(APIView):
    """
    Inicia el flujo OAuth2: devuelve la URL de Google a la que el
    frontend debe redirigir al usuario. El `state` incluye el ID del
    usuario firmado para poder asociarlo de forma segura en el callback
    (que es una petición del navegador sin cabecera de autenticación
    JWT).
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        state = _signer.sign(str(request.user.pk))
        url = gcal.obtener_url_autorizacion(state)
        return Response({"url": url})


class GoogleCalendarCallbackView(APIView):
    """
    Callback al que Google redirige tras la autorización. No requiere
    autenticación JWT (es una redirección del navegador): el usuario se
    identifica mediante el `state` firmado generado en
    GoogleCalendarConectarView.

    Tras guardar las credenciales, redirige al frontend a una pantalla
    de confirmación.
    """
    permission_classes = []
    authentication_classes = []

    def get(self, request):
        from django.contrib.auth import get_user_model
        User = get_user_model()

        state = request.query_params.get("state")
        code = request.query_params.get("code")
        error = request.query_params.get("error")

        if error:
            return redirect(f"{settings.FRONTEND_URL}/ajustes/google-calendar?error={error}")

        if not state or not code:
            return redirect(f"{settings.FRONTEND_URL}/ajustes/google-calendar?error=parametros_invalidos")

        try:
            user_id = _signer.unsign(state, max_age=600)
        except BadSignature:
            return redirect(f"{settings.FRONTEND_URL}/ajustes/google-calendar?error=state_invalido")

        try:
            user = User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return redirect(f"{settings.FRONTEND_URL}/ajustes/google-calendar?error=usuario_no_encontrado")

        credentials = gcal.intercambiar_codigo_por_credenciales(code)
        gcal.guardar_credenciales(user, credentials)

        LogAuditoria.objects.create(
            usuario_accion=user,
            usuario_afectado=user,
            accion="google_calendar_conectado",
            modelo_afectado="CredencialGoogleCalendar",
            ip_address=get_current_ip(),
        )

        return redirect(f"{settings.FRONTEND_URL}/ajustes/google-calendar?conectado=1")


class GoogleCalendarEstadoView(APIView):
    """
    Estado de la conexión de Google Calendar del usuario actual:
    si está conectado, calendario seleccionado y última sincronización.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        credencial = CredencialGoogleCalendar.objects.filter(user=request.user).first()
        if not credencial:
            return Response({"conectado": False})

        data = CredencialGoogleCalendarSerializer(credencial).data
        data["conectado"] = True
        return Response(data)


class GoogleCalendarDesconectarView(APIView):
    """
    Elimina las credenciales de Google Calendar del usuario. No borra
    los eventos ya sincronizados en Google (el usuario puede seguir
    viéndolos, pero dejarán de actualizarse).
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        eliminadas, _ = CredencialGoogleCalendar.objects.filter(user=request.user).delete()
        if eliminadas:
            LogAuditoria.objects.create(
                usuario_accion=request.user,
                usuario_afectado=request.user,
                accion="google_calendar_desconectado",
                modelo_afectado="CredencialGoogleCalendar",
                ip_address=get_current_ip(),
            )
        return Response({"detail": "Google Calendar desconectado."})


class GoogleCalendarSincronizarAhoraView(APIView):
    """
    Fuerza la sincronización inmediata de un evento concreto (o de
    todos los eventos futuros si no se indica `evento_id`) con el
    Google Calendar del usuario actual. Pensado para administración.
    """
    permission_classes = [EsAdminGestorOSupervisor]

    def post(self, request):
        credencial = CredencialGoogleCalendar.objects.filter(
            user=request.user, sincronizacion_activa=True
        ).first()
        if not credencial:
            return Response(
                {"detail": "No tienes Google Calendar conectado o la sincronización está desactivada."},
                status=400,
            )

        evento_id = request.data.get("evento_id")
        if evento_id:
            eventos = EventoTrabajo.objects.filter(pk=evento_id)
            if not eventos.exists():
                return Response({"detail": "Evento no encontrado."}, status=404)
        else:
            eventos = EventoTrabajo.objects.filter(
                fecha_fin__gte=timezone.now(),
                fase__in=[EventoTrabajo.Fase.PLANIFICADO, EventoTrabajo.Fase.EN_CURSO],
            )

        sincronizados = []
        errores = []
        for evento in eventos:
            try:
                google_id = gcal.crear_o_actualizar_evento_google(credencial, evento)
                if google_id != evento.google_calendar_event_id:
                    evento.google_calendar_event_id = google_id
                    evento.save(update_fields=["google_calendar_event_id"])
                sincronizados.append(evento.id)
            except Exception as exc:
                errores.append({"evento_id": evento.id, "error": str(exc)})

        credencial.ultima_sincronizacion = timezone.now()
        credencial.save(update_fields=["ultima_sincronizacion"])

        return Response({"sincronizados": sincronizados, "errores": errores})
