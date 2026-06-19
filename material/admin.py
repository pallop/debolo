from django.contrib import admin

from .models import (
    AsignacionMaterial,
    CategoriaMaterial,
    Material,
    ProveedorAlquiler,
    ProveedorHabitualMaterial,
)


@admin.register(CategoriaMaterial)
class CategoriaMaterialAdmin(admin.ModelAdmin):
    list_display = ("nombre",)
    search_fields = ("nombre",)


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = (
        "nombre", "referencia_interna", "categoria", "unidad_medida",
        "cantidad_real", "cantidad_pronosticada", "favorito", "activo",
    )
    list_filter = ("categoria", "activo", "favorito", "unidad_medida")
    search_fields = ("nombre", "referencia_interna")
    autocomplete_fields = ("categoria",)


@admin.register(ProveedorAlquiler)
class ProveedorAlquilerAdmin(admin.ModelAdmin):
    list_display = ("nombre", "contacto_nombre", "telefono", "email", "activo")
    list_filter = ("activo",)
    search_fields = ("nombre", "contacto_nombre", "email")


@admin.register(ProveedorHabitualMaterial)
class ProveedorHabitualMaterialAdmin(admin.ModelAdmin):
    list_display = ("material", "proveedor", "precio_alquiler_referencia", "ultima_vez_usado")
    list_filter = ("proveedor",)
    search_fields = ("material__nombre", "proveedor__nombre")
    autocomplete_fields = ("material", "proveedor")


@admin.register(AsignacionMaterial)
class AsignacionMaterialAdmin(admin.ModelAdmin):
    list_display = (
        "material", "evento", "cantidad", "cubierto_con_alquiler",
        "proveedor_alquiler", "coste_alquiler",
    )
    list_filter = ("cubierto_con_alquiler",)
    search_fields = ("material__nombre", "evento__titulo")
    autocomplete_fields = ("material", "evento", "proveedor_alquiler")
    readonly_fields = ("creado_por", "creado_en")
