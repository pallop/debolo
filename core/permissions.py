from rest_framework import permissions

ROLES_ADMIN = ("admin", "gestor_rrhh")


def _rol(user):
    perfil = getattr(user, "perfil", None)
    return getattr(perfil, "rol", None)


class EsAdminOGestor(permissions.BasePermission):
    """
    Permite acceso completo a usuarios con rol admin o gestor_rrhh.
    """

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and _rol(request.user) in ROLES_ADMIN)


class EsAdminGestorOSupervisor(permissions.BasePermission):
    """
    Permite acceso a admin, gestor_rrhh y supervisor (este último
    normalmente filtrado a su propio equipo en la vista).
    """

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and _rol(request.user) in (*ROLES_ADMIN, "supervisor")
        )


class EsPropietarioOAdmin(permissions.BasePermission):
    """
    Permite el acceso si el objeto pertenece al usuario autenticado,
    o si el usuario es admin/gestor_rrhh/supervisor.

    Se espera que el objeto tenga un atributo `perfil` o sea él mismo
    un PerfilUsuario.
    """

    def has_object_permission(self, request, view, obj):
        if _rol(request.user) in (*ROLES_ADMIN, "supervisor"):
            return True

        perfil_obj = getattr(obj, "perfil", obj)
        return perfil_obj == getattr(request.user, "perfil", None)


class NoEsExterno(permissions.BasePermission):
    """
    Bloquea el acceso a trabajadores externos. Útil para endpoints que
    exponen información interna (convenio, horas anuales, otros
    usuarios, etc.).
    """

    def has_permission(self, request, view):
        perfil = getattr(request.user, "perfil", None)
        return bool(perfil and not perfil.es_externo)
