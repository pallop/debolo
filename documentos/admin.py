from django.contrib import admin

from .models import AsignacionVehiculo, Documento, Vehiculo


@admin.register(Documento)
class DocumentoAdmin(admin.ModelAdmin):
    list_display = (
        "titulo", "tipo", "evento_asociado", "usuario_asociado",
        "importe", "estado_validacion", "subido_por", "fecha_subida",
    )
    list_filter = ("tipo", "estado_validacion")
    search_fields = ("titulo", "usuario_asociado__nombre", "usuario_asociado__apellidos")
    autocomplete_fields = ("evento_asociado", "usuario_asociado", "subido_por")
    readonly_fields = ("fecha_subida",)


@admin.register(Vehiculo)
class VehiculoAdmin(admin.ModelAdmin):
    list_display = ("matricula", "marca", "modelo", "itv_caducidad", "seguro_caducidad", "activo")
    list_filter = ("activo",)
    search_fields = ("matricula", "marca", "modelo")


@admin.register(AsignacionVehiculo)
class AsignacionVehiculoAdmin(admin.ModelAdmin):
    list_display = ("vehiculo", "perfil", "evento", "fecha_inicio", "fecha_fin", "km_inicio", "km_fin")
    list_filter = ("vehiculo",)
    search_fields = ("vehiculo__matricula", "perfil__nombre", "perfil__apellidos")
    autocomplete_fields = ("vehiculo", "perfil", "evento")
