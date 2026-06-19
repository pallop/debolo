from django.contrib import admin

from .models import (
    AsignacionEvento,
    BloqueoCalendario,
    ChecklistItemEvento,
    CredencialGoogleCalendar,
    DiaSolicitado,
    DisponibilidadNoLaboral,
    EventoTrabajo,
    GeoZona,
    HistorialFaseEvento,
    Irregularidad,
    MemoriaEvento,
    Proyecto,
    RolHabilitado,
    RolProduccion,
    SolicitudAusencia,
)


class AsignacionEventoInline(admin.TabularInline):
    model = AsignacionEvento
    extra = 1
    autocomplete_fields = ("perfil", "rol")


class HistorialFaseEventoInline(admin.TabularInline):
    model = HistorialFaseEvento
    extra = 0
    readonly_fields = ("fase_anterior", "fase_nueva", "cambiado_por", "notas", "creado_en")
    can_delete = False


class ChecklistItemEventoInline(admin.TabularInline):
    model = ChecklistItemEvento
    extra = 1
    fields = ("texto", "completado", "orden")


@admin.register(RolProduccion)
class RolProduccionAdmin(admin.ModelAdmin):
    list_display = ("nombre", "es_encargado_evento", "activo", "orden")
    list_filter = ("es_encargado_evento", "activo")
    search_fields = ("nombre",)


@admin.register(RolHabilitado)
class RolHabilitadoAdmin(admin.ModelAdmin):
    list_display = ("perfil", "rol", "nivel")
    list_filter = ("rol",)
    search_fields = ("perfil__nombre", "perfil__apellidos")
    autocomplete_fields = ("perfil", "rol")


@admin.register(GeoZona)
class GeoZonaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "latitud", "longitud", "radio_metros", "activa")
    list_filter = ("activa",)
    search_fields = ("nombre",)


@admin.register(Proyecto)
class ProyectoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "codigo", "cliente", "activo")
    list_filter = ("activo",)
    search_fields = ("nombre", "codigo", "cliente")


@admin.register(EventoTrabajo)
class EventoTrabajoAdmin(admin.ModelAdmin):
    list_display = (
        "titulo", "fecha_inicio", "fecha_fin", "fase",
        "encargado", "proyecto", "geozona", "es_plantilla", "creado_por",
    )
    list_filter = ("fase", "es_plantilla", "proyecto", "geozona")
    search_fields = ("titulo", "ubicacion")
    date_hierarchy = "fecha_inicio"
    autocomplete_fields = ("encargado", "geozona", "proyecto", "clonado_desde")
    inlines = [AsignacionEventoInline, ChecklistItemEventoInline, HistorialFaseEventoInline]
    readonly_fields = ("creado_por", "creado_en", "actualizado_en", "google_calendar_event_id")


@admin.register(AsignacionEvento)
class AsignacionEventoAdmin(admin.ModelAdmin):
    list_display = ("perfil", "evento", "rol", "confirmado", "creado_en")
    list_filter = ("confirmado", "rol")
    search_fields = ("perfil__nombre", "perfil__apellidos", "evento__titulo")
    autocomplete_fields = ("perfil", "evento", "rol")


@admin.register(BloqueoCalendario)
class BloqueoCalendarioAdmin(admin.ModelAdmin):
    list_display = (
        "perfil", "fecha_inicio", "fecha_fin", "motivo",
        "horas_congeladas", "descanso_respetado", "creado_por",
    )
    list_filter = ("fecha_inicio", "descanso_respetado")
    search_fields = ("motivo", "perfil__nombre", "perfil__apellidos")
    autocomplete_fields = ("perfil",)


class DiaSolicitadoInline(admin.TabularInline):
    model = DiaSolicitado
    extra = 0


@admin.register(SolicitudAusencia)
class SolicitudAusenciaAdmin(admin.ModelAdmin):
    list_display = (
        "perfil", "tipo", "estado", "fecha_inicio", "fecha_fin",
        "fijada_por_empresa", "resuelto_por", "fecha_resolucion",
    )
    list_filter = ("tipo", "estado", "fijada_por_empresa")
    search_fields = ("perfil__nombre", "perfil__apellidos", "motivo_solicitud")
    autocomplete_fields = ("perfil", "resuelto_por")
    inlines = [DiaSolicitadoInline]
    readonly_fields = ("resuelto_por", "fecha_resolucion", "creado_en")


@admin.register(DisponibilidadNoLaboral)
class DisponibilidadNoLaboralAdmin(admin.ModelAdmin):
    list_display = ("perfil", "fecha_inicio", "fecha_fin", "motivo")
    search_fields = ("perfil__nombre", "perfil__apellidos", "motivo")
    autocomplete_fields = ("perfil",)


@admin.register(Irregularidad)
class IrregularidadAdmin(admin.ModelAdmin):
    list_display = (
        "tipo", "gravedad", "perfil", "evento",
        "detectada_en", "resuelta", "resuelta_por",
    )
    list_filter = ("tipo", "gravedad", "resuelta")
    search_fields = ("perfil__nombre", "perfil__apellidos", "descripcion")
    autocomplete_fields = ("perfil", "evento", "bloqueo", "resuelta_por")
    readonly_fields = ("detectada_en",)
    date_hierarchy = "detectada_en"


@admin.register(CredencialGoogleCalendar)
class CredencialGoogleCalendarAdmin(admin.ModelAdmin):
    list_display = (
        "user", "calendar_id", "sincronizacion_activa",
        "ultima_sincronizacion", "token_expiry",
    )
    list_filter = ("sincronizacion_activa",)
    search_fields = ("user__username", "user__email")
    readonly_fields = (
        "access_token", "refresh_token", "token_expiry", "scope",
        "creado_en", "actualizado_en",
    )


@admin.register(MemoriaEvento)
class MemoriaEventoAdmin(admin.ModelAdmin):
    list_display = ("evento", "valoracion", "creado_por", "creado_en")
    search_fields = ("evento__titulo", "notas")
    autocomplete_fields = ("evento",)
    readonly_fields = ("creado_por", "creado_en", "actualizado_en")
