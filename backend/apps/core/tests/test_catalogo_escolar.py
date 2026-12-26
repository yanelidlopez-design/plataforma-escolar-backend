"""Pruebas para el servicio de catálogos educativos base (Etapa 1).

Valida que asegurar_catalogos_base cree de forma idempotente:
- 3 niveles (Preescolar, Primaria, Media General)
- 8 secciones (A–H)
- 14 grados (Preescolar a 2do Diversificado) por institución

Y que al crear una institución SaaS se generen automáticamente sus catálogos,
permitiendo además registrar secciones extra vía POST /api/core/secciones/.
"""

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from apps.core.models import (
    GradosAcademicos,
    Institucion,
    NivelesEducativos,
    Secciones,
    Usuarios,
)
from apps.core.services.catalogo_escolar import asegurar_catalogos_base


def _crear_usuario(nombre_usuario, email, password, rol, institucion=None, activo=True):
    usuario = Usuarios(
        nombre_usuario=nombre_usuario,
        email=email,
        clave_hash='placeholder',
        rol=rol,
        activo=activo,
        institucion=institucion,
    )
    usuario.set_password(password)
    usuario.save()
    return usuario


def _login(client, nombre_usuario, password):
    return client.post(
        '/api/core/token/',
        {'nombre_usuario': nombre_usuario, 'password': password},
        format='json',
    )


@pytest.mark.django_db
class TestAsegurarCatalogosBase:
    """El servicio de catálogos es idempotente y aislado por institución."""

    def test_crea_niveles_secciones_y_grados_base_inst1(self, tablas_legacy):
        resumen = asegurar_catalogos_base(institucion_id=1)

        niveles = NivelesEducativos.objects.count()
        secciones = Secciones.objects.count()
        grados = GradosAcademicos.objects.filter(institucion_id=1).count()

        assert niveles == 3
        assert secciones == 8
        assert grados == 14
        assert len(resumen['niveles']) == 3
        assert len(resumen['secciones']) == 8
        assert len(resumen['grados']) == 14

        nombres_nivel = set(NivelesEducativos.objects.values_list('nombre_nivel', flat=True))
        assert nombres_nivel == {'Preescolar', 'Primaria', 'Media General'}

        nombres_seccion = set(Secciones.objects.values_list('nombre_seccion', flat=True))
        assert nombres_seccion == {'A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'}

        nombres_grado = set(
            GradosAcademicos.objects.filter(institucion_id=1)
            .values_list('nombre_grado', flat=True)
        )
        assert nombres_grado == {
            'Inicial 1', 'Inicial 2', 'Inicial 3',
            '1er Grado', '2do Grado', '3er Grado', '4to Grado', '5to Grado', '6to Grado',
            '7mo Grado (1er Año)', '8vo Grado (2do Año)', '9no Grado (3er Año)',
            '1ro Diversificado (4to Año)', '2do Diversificado (5to Año)',
        }

    def test_es_idempotente_no_duplica(self, tablas_legacy):
        asegurar_catalogos_base(institucion_id=1)
        asegurar_catalogos_base(institucion_id=1)
        asegurar_catalogos_base(institucion_id=1)

        assert NivelesEducativos.objects.count() == 3
        assert Secciones.objects.count() == 8
        assert GradosAcademicos.objects.filter(institucion_id=1).count() == 14

    def test_aislado_por_institucion(self, tablas_legacy):
        """Cada institución obtiene sus propios grados y materias sin duplicar los de la otra."""
        from apps.academico.models import Materia
        from apps.core.models import Institucion

        Institucion.objects.get_or_create(pk=2, defaults={'nombre': 'Institución 2'})
        asegurar_catalogos_base(institucion_id=1)
        asegurar_catalogos_base(institucion_id=2)

        assert GradosAcademicos.objects.filter(institucion_id=1).count() == 14
        assert GradosAcademicos.objects.filter(institucion_id=2).count() == 14
        assert Materia.objects.filter(institucion_id=1).count() == 12
        assert Materia.objects.filter(institucion_id=2).count() == 12
        assert NivelesEducativos.objects.count() == 3
        assert Secciones.objects.count() == 8

    def test_orden_grados_secuencial(self, tablas_legacy):
        asegurar_catalogos_base(institucion_id=1)
        grados = list(
            GradosAcademicos.objects.filter(institucion_id=1)
            .order_by('orden')
            .values_list('nombre_grado', flat=True)
        )
        assert grados == [
            'Inicial 1', 'Inicial 2', 'Inicial 3',
            '1er Grado', '2do Grado', '3er Grado', '4to Grado', '5to Grado', '6to Grado',
            '7mo Grado (1er Año)', '8vo Grado (2do Año)', '9no Grado (3er Año)',
            '1ro Diversificado (4to Año)', '2do Diversificado (5to Año)',
        ]


@pytest.mark.django_db
class TestCreacionInstitucionSaaSGeneraCatalogos:
    """Al crear una escuela desde el panel SaaS, nace con sus catálogos base."""

    def test_superadmin_crea_institucion_y_se_generan_grados(self, tablas_legacy):
        inst_root = Institucion.objects.create(
            nombre='Plataforma GAAE', activo=True, plan='ENTERPRISE'
        )
        _crear_usuario(
            'dueno.saas', 'dueno@gaae.test', 'ClaveSegura-2026!',
            rol='SUPERADMIN', institucion=inst_root,
        )

        client = APIClient()
        login_res = _login(client, 'dueno.saas', 'ClaveSegura-2026!')
        assert login_res.status_code == status.HTTP_200_OK
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {login_res.data["access"]}')

        create_res = client.post(
            '/api/core/saas/instituciones/',
            {
                'nombre': 'U.E. Nuevo Horizonte',
                'admin_nombre_usuario': 'admin.horizonte',
                'admin_email': 'admin@horizonte.test',
                'admin_password': 'ClaveSegura-2026!',
            },
            format='json',
        )
        assert create_res.status_code == status.HTTP_201_CREATED
        nueva_inst_id = create_res.data['id_institucion']

        # Los catálogos base se generaron automáticamente para la nueva institución
        assert NivelesEducativos.objects.count() == 3
        assert Secciones.objects.count() == 8
        assert GradosAcademicos.objects.filter(institucion_id=nueva_inst_id).count() == 14

    def test_seccion_extra_es_registrable_via_api(self, tablas_legacy):
        """Un administrador puede crear secciones adicionales (ej. 'I', 'J')."""
        # Primero se aseguran las secciones base A–H (8 secciones)
        asegurar_catalogos_base(institucion_id=1)

        inst = Institucion.objects.create(
            nombre='Colegio Con Mas Secciones', activo=True, plan='ESTANDAR'
        )
        _crear_usuario(
            'admin.extra', 'admin.extra@colegio.test', 'ClaveSegura-2026!',
            rol='ADMINISTRADOR', institucion=inst,
        )

        client = APIClient()
        login_res = _login(client, 'admin.extra', 'ClaveSegura-2026!')
        assert login_res.status_code == status.HTTP_200_OK
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {login_res.data["access"]}')

        res = client.post(
            '/api/core/secciones/',
            {'nombre_seccion': 'I'},
            format='json',
        )
        assert res.status_code == status.HTTP_201_CREATED
        assert Secciones.objects.filter(nombre_seccion='I').exists()

        res_j = client.post(
            '/api/core/secciones/',
            {'nombre_seccion': 'J'},
            format='json',
        )
        assert res_j.status_code == status.HTTP_201_CREATED
        assert Secciones.objects.count() == 10  # A–H (8) + I + J (2)