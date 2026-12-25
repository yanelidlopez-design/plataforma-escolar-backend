"""Mixins reutilizables para aislamiento multi-tenant (SaaS).

Responsabilidad única: filtrar querysets por la institución del usuario
autenticado y forzar la institución al crear registros, sin acoplar la lógica
de aislamiento a cada vista individual.
"""

from django.db.models import Q
from rest_framework.exceptions import PermissionDenied


class TenantQuerysetMixin:
    """
    Mixin para aislar datos por institución en vistas DRF.

    Atributo configurable por vista:
        tenant_lookup_field: nombre del campo de filtro en el queryset.
                             Ejemplos: 'institucion_id', 'alumno__institucion_id',
                             'inscripcion__alumno__institucion_id'.
    """

    tenant_lookup_field = 'institucion_id'

    def get_queryset(self):
        """
        Filtra el queryset base por la institución del usuario autenticado.

        - SUPERADMIN con ?institucion_id=X: filtra por X.
        - SUPERADMIN sin param: devuelve todos los registros.
        - Cualquier otro usuario autenticado: filtra estrictamente por
          su propia institución.
        """
        qs = super().get_queryset()
        user = self.request.user

        # Usuario no autenticado: no devolver nada
        if not user or not getattr(user, 'is_authenticated', False):
            return qs.none()

        # Obtener institucion_id del usuario (con fallback a 1 para legacy)
        user_inst_id = getattr(user, 'institucion_id', None) or 1
        es_superadmin = getattr(user, 'es_superadmin', False)

        if es_superadmin:
            institucion_param = self.request.query_params.get('institucion_id')
            if institucion_param:
                try:
                    return qs.filter(**{self.tenant_lookup_field: int(institucion_param)})
                except (ValueError, TypeError):
                    return qs.none()
            # Sin parámetro: devolver todo (superadmin ve todas las instituciones)
            return qs

        # Institución base/legacy (#1): incluir registros antiguos con NULL
        if user_inst_id == 1:
            return qs.filter(
                Q(**{self.tenant_lookup_field: 1})
                | Q(**{f'{self.tenant_lookup_field}__isnull': True})
            )

        # Cualquier otro colegio: aislamiento estricto sin incluir nulos
        return qs.filter(**{self.tenant_lookup_field: user_inst_id})

    def perform_create(self, serializer):
        """
        Forza la institución del usuario autenticado al crear un registro.

        - Si el modelo del serializer tiene el campo 'institucion' o
          'institucion_id' y no viene explícito en los datos, se asigna
          automáticamente la institución del usuario.
        - SUPERADMIN puede especificar una institución diferente.
        """
        user = self.request.user
        institucion_id = getattr(user, 'institucion_id', None) or 1
        es_superadmin = getattr(user, 'es_superadmin', False)

        model = serializer.Meta.model
        field_names = {f.name for f in model._meta.get_fields()}

        # Si el modelo no tiene campo de institución, no hacer nada especial
        if 'institucion' not in field_names and 'institucion_id' not in field_names:
            serializer.save()
            return

        # Si el usuario envió explícitamente una institución y es superadmin,
        # respetar su elección
        validated = getattr(serializer, 'validated_data', {})
        if es_superadmin and ('institucion' in validated or 'institucion_id' in validated):
            serializer.save()
            return

        # Forzar la institución del usuario autenticado
        validated.pop('institucion', None)
        validated.pop('institucion_id', None)
        serializer.save(institucion_id=institucion_id)

    def check_permissions(self, request):
        """
        Extiende check_permissions para denegar acceso si la institución
        del usuario está suspendida y no es superadmin.
        """
        super().check_permissions(request)

        user = request.user
        if not user or not getattr(user, 'is_authenticated', False):
            return

        es_superadmin = getattr(user, 'es_superadmin', False)
        institucion = getattr(user, 'institucion', None)
        if (
            institucion is not None
            and not institucion.activo
            and not es_superadmin
        ):
            raise PermissionDenied(
                'El acceso para esta institución educativa se encuentra '
                'suspendido. Contacte al soporte de G.A.A.E.'
            )