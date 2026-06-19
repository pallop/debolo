from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.http import HttpResponse
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import generics, status, viewsets
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.middleware import get_current_ip
from core.models import LogAuditoria, Notificacion
from core.permissions import EsAdminGestorOSupervisor, EsAdminOGestor

from .importacion_exportacion import (
    exportar_personal_a_excel,
    generar_plantilla_importacion_personal,
    importar_personal_desde_excel,
)
from .models import EmpresaExterna, PerfilUsuario
from .serializers import (
    CrearUsuarioSerializer,
    EmpresaExternaSerializer,
    PerfilUsuarioMinimoSerializer,
    PerfilUsuarioSerializer,
)

User = get_user_model()


class MiPerfilView(generics.RetrieveUpdateAPIView):
    """
    Permite a cualquier usuario autenticado ver y editar su propio
    perfil (campos no sensibles). Cambios de rol, bloqueo, categoría de
    convenio, etc. quedan reservados a administración mediante
    PerfilUsuarioViewSet.
    """
    serializer_class = PerfilUsuarioSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user.perfil


class PerfilUsuarioViewSet(viewsets.ModelViewSet):
    """
    CRUD de perfiles de usuario para administración (admin / gestor_rrhh).
    Los supervisores tienen acceso de solo lectura a los perfiles de su
    equipo (subordinados).

    Los trabajadores externos NUNCA acceden a este endpoint: usan
    `PerfilesVisiblesView` para ver la información mínima de sus
    compañeros de evento.
    """
    queryset = PerfilUsuario.objects.select_related(
        "user", "empresa_externa", "categoria_convenio"
    ).all()
    serializer_class = PerfilUsuarioSerializer
    permission_classes = [EsAdminGestorOSupervisor]
    filterset_fields = ["tipo", "rol", "empresa_externa", "bloqueado"]

    def get_queryset(self):
        qs = super().get_queryset()
        perfil = self.request.user.perfil
        if perfil.rol == PerfilUsuario.RolSistema.SUPERVISOR:
            return qs.filter(supervisor=perfil)
        return qs

    def update(self, request, *args, **kwargs):
        # Solo admin/gestor_rrhh pueden modificar; supervisores son solo lectura.
        if request.user.perfil.rol == PerfilUsuario.RolSistema.SUPERVISOR:
            return Response(
                {"detail": "Los supervisores no pueden editar perfiles."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        # Reutiliza la comprobación de permisos de update, manteniendo
        # el carácter parcial del PATCH (partial=True lo añade DRF).
        kwargs["partial"] = True
        return self.update(request, *args, **kwargs)


class CrearUsuarioView(generics.CreateAPIView):
    """
    Alta de un nuevo trabajador (interno o externo) por parte de
    administración. Crea User + PerfilUsuario en una sola operación.
    """
    serializer_class = CrearUsuarioSerializer
    permission_classes = [EsAdminOGestor]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        perfil = serializer.save()

        LogAuditoria.objects.create(
            usuario_accion=request.user,
            accion="alta_usuario",
            modelo_afectado="PerfilUsuario",
            objeto_id=str(perfil.id),
            ip_address=get_current_ip(),
        )

        # Devolvemos el perfil con el serializer de lectura, que sabe
        # representar correctamente los campos derivados (username y
        # email viven en el User relacionado, no en el PerfilUsuario).
        salida = PerfilUsuarioSerializer(perfil, context=self.get_serializer_context())
        return Response(salida.data, status=status.HTTP_201_CREATED)


class BloquearUsuarioView(APIView):
    """
    Bloquea o desbloquea el acceso de un usuario al sistema. Solo
    admin/gestor_rrhh. Queda registrado en el log de auditoría.
    """
    permission_classes = [EsAdminOGestor]

    def post(self, request, pk):
        try:
            perfil = PerfilUsuario.objects.get(pk=pk)
        except PerfilUsuario.DoesNotExist:
            return Response({"detail": "Perfil no encontrado."}, status=404)

        bloquear = request.data.get("bloqueado", True)
        motivo = request.data.get("motivo", "")

        if bloquear and not motivo:
            return Response(
                {"detail": "Debe indicar un motivo para bloquear al usuario."},
                status=400,
            )

        perfil.bloqueado = bool(bloquear)
        perfil.motivo_bloqueo = motivo if bloquear else ""
        perfil.bloqueado_en = timezone.now() if bloquear else None
        perfil.bloqueado_por = request.user if bloquear else None
        perfil.save()

        # El usuario no podrá autenticarse de nuevo si está bloqueado
        perfil.user.is_active = not bloquear
        perfil.user.save(update_fields=["is_active"])

        LogAuditoria.objects.create(
            usuario_accion=request.user,
            usuario_afectado=perfil.user,
            accion="bloqueo_usuario" if bloquear else "desbloqueo_usuario",
            modelo_afectado="PerfilUsuario",
            objeto_id=str(perfil.pk),
            detalle=motivo,
            ip_address=get_current_ip(),
        )

        Notificacion.objects.create(
            destinatario=perfil.user,
            tipo=Notificacion.Tipo.BLOQUEO,
            mensaje=(
                f"Tu cuenta ha sido bloqueada. Motivo: {motivo}"
                if bloquear
                else "Tu cuenta ha sido desbloqueada."
            ),
        )

        return Response(PerfilUsuarioSerializer(perfil).data)


class PerfilesVisiblesView(generics.ListAPIView):
    """
    Lista de perfiles que el usuario actual puede ver con información
    mínima: para trabajadores externos, solo compañeros asignados a los
    mismos eventos. Para internos, todo el listado básico.
    """
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        perfil = self.request.user.perfil
        if perfil.es_externo:
            return PerfilUsuarioMinimoSerializer
        return PerfilUsuarioSerializer

    def get_queryset(self):
        perfil = self.request.user.perfil
        if perfil.es_externo:
            from calendario.models import AsignacionEvento

            eventos_ids = AsignacionEvento.objects.filter(perfil=perfil).values_list(
                "evento_id", flat=True
            )
            companeros_ids = (
                AsignacionEvento.objects.filter(evento_id__in=eventos_ids)
                .values_list("perfil_id", flat=True)
                .distinct()
            )
            return PerfilUsuario.objects.filter(pk__in=companeros_ids)

        return PerfilUsuario.objects.filter(bloqueado=False)


class EmpresaExternaViewSet(viewsets.ModelViewSet):
    queryset = EmpresaExterna.objects.all()
    serializer_class = EmpresaExternaSerializer
    permission_classes = [EsAdminOGestor]


# ----------------------------------------------------------------------
# Recuperación de contraseña
# ----------------------------------------------------------------------

class SolicitarResetPasswordView(APIView):
    """
    Inicia el flujo de recuperación de contraseña: genera un token y
    envía un email con el enlace al frontend. No revela si el email
    existe o no (mismo mensaje siempre) para evitar enumeración de
    usuarios.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get("email", "").strip().lower()
        respuesta_generica = Response(
            {"detail": "Si el email existe, recibirás instrucciones para restablecer tu contraseña."}
        )

        if not email:
            return Response({"detail": "El email es obligatorio."}, status=400)

        try:
            user = User.objects.get(email__iexact=email, is_active=True)
        except User.DoesNotExist:
            return respuesta_generica

        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        enlace = f"{settings.FRONTEND_URL}/restablecer-password/{uid}/{token}/"

        send_mail(
            subject="Recuperación de contraseña",
            message=(
                "Has solicitado restablecer tu contraseña.\n\n"
                f"Pulsa en el siguiente enlace (válido 24 horas):\n{enlace}\n\n"
                "Si no has solicitado este cambio, ignora este mensaje."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
        )

        return respuesta_generica


class ConfirmarResetPasswordView(APIView):
    """
    Valida el token recibido por email y establece la nueva contraseña.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        uidb64 = request.data.get("uid")
        token = request.data.get("token")
        nueva_password = request.data.get("password")

        if not all([uidb64, token, nueva_password]):
            return Response({"detail": "Datos incompletos."}, status=400)

        if len(nueva_password) < 8:
            return Response(
                {"detail": "La contraseña debe tener al menos 8 caracteres."}, status=400
            )

        try:
            uid = force_str(urlsafe_base64_decode(uidb64))
            user = User.objects.get(pk=uid)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return Response({"detail": "Enlace no válido."}, status=400)

        if not default_token_generator.check_token(user, token):
            return Response({"detail": "Enlace no válido o caducado."}, status=400)

        user.set_password(nueva_password)
        user.must_change_password = False
        user.save()

        LogAuditoria.objects.create(
            usuario_accion=user,
            usuario_afectado=user,
            accion="reset_password",
            modelo_afectado="User",
            objeto_id=str(user.pk),
            ip_address=get_current_ip(),
        )

        return Response({"detail": "Contraseña actualizada correctamente."})


# ----------------------------------------------------------------------
# Importación / exportación Excel de personal
# ----------------------------------------------------------------------

class PlantillaImportacionPersonalView(APIView):
    """
    Descarga una plantilla Excel con las columnas esperadas para la
    importación masiva de personal, incluyendo una fila de ejemplo.
    """
    permission_classes = [EsAdminOGestor]

    def get(self, request):
        buffer = generar_plantilla_importacion_personal()
        response = HttpResponse(
            buffer.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="plantilla_importacion_personal.xlsx"'
        return response


class ImportarPersonalView(APIView):
    """
    Importación masiva de personal desde un archivo Excel (multipart,
    campo 'archivo'). Cada fila se procesa de forma independiente: los
    errores en filas concretas no impiden la importación del resto.
    """
    permission_classes = [EsAdminOGestor]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        archivo = request.FILES.get("archivo")
        if not archivo:
            return Response({"detail": "Debes adjuntar un archivo Excel en el campo 'archivo'."}, status=400)

        resultado = importar_personal_desde_excel(archivo)

        LogAuditoria.objects.create(
            usuario_accion=request.user,
            accion="importacion_personal",
            modelo_afectado="PerfilUsuario",
            detalle=(
                f"Creados: {len(resultado['creados'])}. "
                f"Errores: {len(resultado['errores'])}."
            ),
            ip_address=get_current_ip(),
        )

        status_code = status.HTTP_201_CREATED if resultado["creados"] else status.HTTP_200_OK
        return Response(resultado, status=status_code)


class ExportarPersonalView(APIView):
    """
    Exporta el listado de personal (filtrable por los mismos parámetros
    que PerfilUsuarioViewSet: tipo, rol, empresa_externa, bloqueado) a
    un archivo Excel descargable.
    """
    permission_classes = [EsAdminGestorOSupervisor]

    def get(self, request):
        qs = PerfilUsuario.objects.all()

        if request.user.perfil.rol == PerfilUsuario.RolSistema.SUPERVISOR:
            qs = qs.filter(supervisor=request.user.perfil)

        for campo in ("tipo", "rol", "empresa_externa", "bloqueado"):
            valor = request.query_params.get(campo)
            if valor is not None:
                qs = qs.filter(**{campo: valor})

        buffer = exportar_personal_a_excel(qs)
        response = HttpResponse(
            buffer.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="personal.xlsx"'
        return response
