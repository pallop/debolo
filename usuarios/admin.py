from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    ConsentimientoPactoExterno,
    EmpresaExterna,
    FichajeManualExterno,
    PactoJornadaExterno,
    PerfilUsuario,
    TokenRecuperacionPassword,
    User,
)


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "is_active", "must_change_password", "is_staff")
    search_fields = ("username", "email")


@admin.register(EmpresaExterna)
class EmpresaExternaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "cif", "activa", "contacto_nombre", "contacto_telefono")
    search_fields = ("nombre", "cif")
    list_filter = ("activa",)


@admin.register(PerfilUsuario)
class PerfilUsuarioAdmin(admin.ModelAdmin):
    list_display = (
        "nombre", "apellidos", "dni_nie", "tipo", "rol", "tipo_jornada",
        "categoria_convenio", "empresa_externa", "bloqueado", "fecha_alta",
    )
    list_filter = ("tipo", "rol", "tipo_jornada", "patron_semanal", "bloqueado", "empresa_externa", "categoria_convenio")
    search_fields = ("nombre", "apellidos", "dni_nie", "user__email", "user__username")
    autocomplete_fields = ("user", "empresa_externa", "categoria_convenio", "supervisor")
    readonly_fields = ("bloqueado_en", "bloqueado_por", "creado_en", "actualizado_en")

    fieldsets = (
        ("Cuenta", {"fields": ("user",)}),
        ("Identificación", {
            "fields": ("nombre", "apellidos", "dni_nie", "telefono", "direccion", "foto")
        }),
        ("Clasificación laboral", {
            "fields": ("tipo", "rol", "empresa_externa", "categoria_convenio", "supervisor")
        }),
        ("Contrato", {
            "fields": (
                "fecha_alta", "fecha_baja", "tipo_jornada", "patron_semanal",
                "horas_semanales_contrato", "horas_anuales_override",
            )
        }),
        ("Bloqueo de acceso", {
            "fields": ("bloqueado", "motivo_bloqueo", "bloqueado_en", "bloqueado_por")
        }),
        ("Metadatos", {"fields": ("creado_en", "actualizado_en")}),
    )


@admin.register(TokenRecuperacionPassword)
class TokenRecuperacionPasswordAdmin(admin.ModelAdmin):
    list_display = ("user", "token", "creado_en", "expira_en", "usado")
    list_filter = ("usado",)
    search_fields = ("user__username", "user__email")
    readonly_fields = ("token", "creado_en")


@admin.register(PactoJornadaExterno)
class PactoJornadaExternoAdmin(admin.ModelAdmin):
    list_display = (
        "perfil", "evento", "tipo_calculo", "resumen_corto",
        "confirmado_administracion", "confirmado_trabajador", "creado_en",
    )
    list_filter = ("tipo_calculo", "confirmado_administracion", "confirmado_trabajador")
    search_fields = ("perfil__nombre", "perfil__apellidos", "evento__titulo")
    autocomplete_fields = ("perfil", "evento")
    readonly_fields = (
        "creado_por", "creado_en",
        "confirmado_administracion_en", "confirmado_trabajador_en",
    )


@admin.register(ConsentimientoPactoExterno)
class ConsentimientoPactoExternoAdmin(admin.ModelAdmin):
    list_display = ("pacto", "token", "aceptado", "dni_nie_introducido", "aceptado_en", "expira_en")
    list_filter = ("aceptado",)
    search_fields = ("pacto__perfil__nombre", "pacto__perfil__apellidos", "dni_nie_introducido")
    readonly_fields = ("token", "aceptado_en", "ip_aceptacion", "creado_en")
    autocomplete_fields = ("pacto",)


@admin.register(FichajeManualExterno)
class FichajeManualExternoAdmin(admin.ModelAdmin):
    list_display = (
        "perfil", "evento", "tipo_registro", "numero_jornadas",
        "hora_entrada", "hora_salida", "registrado_por", "creado_en",
    )
    list_filter = ("tipo_registro",)
    search_fields = ("perfil__nombre", "perfil__apellidos", "evento__titulo")
    autocomplete_fields = ("perfil", "evento")
    readonly_fields = ("registrado_por", "creado_en")
