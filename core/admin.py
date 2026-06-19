from django.contrib import admin

from .models import LogAuditoria, Notificacion


@admin.register(Notificacion)
class NotificacionAdmin(admin.ModelAdmin):
    list_display = ("destinatario", "tipo", "mensaje", "leida", "creado_en")
    list_filter = ("tipo", "leida")
    search_fields = ("destinatario__username", "destinatario__email", "mensaje")
    readonly_fields = ("creado_en",)


@admin.register(LogAuditoria)
class LogAuditoriaAdmin(admin.ModelAdmin):
    list_display = (
        "timestamp", "usuario_accion", "accion",
        "modelo_afectado", "objeto_id", "usuario_afectado", "ip_address",
    )
    list_filter = ("accion", "modelo_afectado")
    search_fields = (
        "usuario_accion__username", "usuario_afectado__username",
        "accion", "modelo_afectado", "objeto_id", "detalle",
    )
    date_hierarchy = "timestamp"
    readonly_fields = [f.name for f in LogAuditoria._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        # La auditoría debe conservarse; no se permite borrado desde el admin
        return False
