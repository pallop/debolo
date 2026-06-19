from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

urlpatterns = [
    # Wizard de instalacion (siempre registrado; las vistas comprueban SETUP_MODE)
    path("setup/", include("setup.urls")),

    # Panel de auto-actualizacion via git (solo superusuarios)
    path("admin/actualizador/", include("core.urls_actualizador")),

    path("admin/", admin.site.urls),

    # Autenticacion JWT
    path("api/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),

    # Apps
    path("api/usuarios/", include("usuarios.urls")),
    path("api/convenios/", include("convenios.urls")),
    path("api/calendario/", include("calendario.urls")),
    path("api/fichajes/", include("fichajes.urls")),
    path("api/documentos/", include("documentos.urls")),
    path("api/material/", include("material.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
