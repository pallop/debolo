from django.contrib import admin

from .models import CategoriaConvenio, ConfiguracionAnual, ConvenioColectivo, DiaFestivo, ResumenHorasAnual


class CategoriaConvenioInline(admin.TabularInline):
    model = CategoriaConvenio
    extra = 1


@admin.register(ConvenioColectivo)
class ConvenioColectivoAdmin(admin.ModelAdmin):
    list_display = (
        "nombre", "ambito", "anio_vigencia",
        "horas_anuales_max", "horas_extra_max_anuales", "activo",
    )
    list_filter = ("activo", "anio_vigencia")
    search_fields = ("nombre", "ambito", "boe_referencia")
    inlines = [CategoriaConvenioInline]


@admin.register(CategoriaConvenio)
class CategoriaConvenioAdmin(admin.ModelAdmin):
    list_display = ("nombre", "convenio", "grupo_profesional", "horas_anuales", "salario_base_mensual")
    list_filter = ("convenio",)
    search_fields = ("nombre", "grupo_profesional")


@admin.register(ResumenHorasAnual)
class ResumenHorasAnualAdmin(admin.ModelAdmin):
    list_display = (
        "perfil", "anio", "horas_convenio_asignadas", "horas_trabajadas",
        "horas_extra", "diferencia_horas", "ultima_actualizacion",
    )
    list_filter = ("anio",)
    search_fields = ("perfil__nombre", "perfil__apellidos", "perfil__dni_nie")
    readonly_fields = ("ultima_actualizacion",)

    @admin.display(description="Diferencia horas")
    def diferencia_horas(self, obj):
        return obj.diferencia_horas


@admin.register(DiaFestivo)
class DiaFestivoAdmin(admin.ModelAdmin):
    list_display = ("fecha", "nombre", "tipo")
    list_filter = ("tipo",)
    search_fields = ("nombre",)
    date_hierarchy = "fecha"


@admin.register(ConfiguracionAnual)
class ConfiguracionAnualAdmin(admin.ModelAdmin):
    list_display = ("anio", "convenio", "completado", "completado_por", "completado_en")
    list_filter = ("completado",)
    autocomplete_fields = ("convenio", "completado_por")
    readonly_fields = ("completado_por", "completado_en")
