from django.contrib import admin

from .models import Fichaje


@admin.register(Fichaje)
class FichajeAdmin(admin.ModelAdmin):
    list_display = (
        "perfil", "tipo", "timestamp", "valido", "dispositivo",
        "editado_manualmente", "editado_por",
    )
    list_filter = ("tipo", "valido", "dispositivo", "editado_manualmente")
    search_fields = ("perfil__nombre", "perfil__apellidos", "perfil__dni_nie")
    date_hierarchy = "timestamp"
    autocomplete_fields = ("perfil", "evento_asociado", "editado_por")
    readonly_fields = ("ip_address", "creado_en")
