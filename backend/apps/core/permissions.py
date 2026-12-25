"""Permisos específicos de la capa core / SaaS."""

from rest_framework.permissions import BasePermission


class EsSuperAdmin(BasePermission):
    """Permite acceso exclusivo al dueño de la plataforma (SUPERADMIN)."""

    def has_permission(self, request, view):
        user = getattr(request, 'user', None)
        if not user or not getattr(user, 'is_authenticated', False):
            return False
        return bool(
            getattr(user, 'es_superadmin', False)
            or getattr(user, 'rol', None) == 'SUPERADMIN'
        )
