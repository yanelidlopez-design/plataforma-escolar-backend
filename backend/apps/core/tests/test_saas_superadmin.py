"""Pruebas unitarias para la API SaaS de SuperAdmin (Fase 3A)."""

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.academico.models import Alumnos
from apps.core.models import Institucion, Usuarios
from apps.personal.models import Profesores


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
class TestSaasSuperAdminAPI:
    """Valida permisos, creación atómica y suspensión de instituciones SaaS."""

    def test_admin_normal_recibe_403_en_saas_instituciones(self, tablas_legacy):
        inst = Institucion.objects.create(nombre='Colegio Base', activo=True, plan='ESTANDAR')
        _crear_usuario(
            'admin.normal',
            'admin.normal@colegio.test',
            'ClaveSegura-2026!',
            rol='ADMINISTRADOR',
            institucion=inst,
        )

        client = APIClient()
        login_res = _login(client, 'admin.normal', 'ClaveSegura-2026!')
        assert login_res.status_code == status.HTTP_200_OK

        client.credentials(HTTP_AUTHORIZATION=f'Bearer {login_res.data["access"]}')
        res_get = client.get('/api/core/saas/instituciones/')
        assert res_get.status_code == status.HTTP_403_FORBIDDEN

        res_post = client.post(
            '/api/core/saas/instituciones/',
            {
                'nombre': 'Colegio Intruso',
                'admin_nombre_usuario': 'admin.intruso',
                'admin_email': 'admin.intruso@colegio.test',
                'admin_password': 'ClaveSegura-2026!',
            },
            format='json',
        )
        assert res_post.status_code == status.HTTP_403_FORBIDDEN

    def test_superadmin_crea_lista_y_suspende_institucion(self, tablas_legacy):
        inst_root = Institucion.objects.create(nombre='Plataforma GAAE', activo=True, plan='ENTERPRISE')
        _crear_usuario(
            'dueno.saas',
            'dueno@gaae.test',
            'ClaveSegura-2026!',
            rol='SUPERADMIN',
            institucion=inst_root,
        )

        client = APIClient()
        login_sa = _login(client, 'dueno.saas', 'ClaveSegura-2026!')
        assert login_sa.status_code == status.HTTP_200_OK
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {login_sa.data["access"]}')

        # 1. Crear nueva institución junto con su primer administrador
        create_res = client.post(
            '/api/core/saas/instituciones/',
            {
                'nombre': 'U.E. Nuevo Horizonte',
                'codigo_dea': 'OD99887766',
                'municipio': 'Miranda',
                'parroquia': 'Calabozo',
                'plan': 'PRO',
                'admin_nombre_usuario': 'admin.horizonte',
                'admin_email': 'admin@horizonte.test',
                'admin_password': 'ClaveSegura-2026!',
            },
            format='json',
        )
        assert create_res.status_code == status.HTTP_201_CREATED
        nueva_inst_id = create_res.data['id_institucion']
        assert create_res.data['nombre'] == 'U.E. Nuevo Horizonte'
        assert create_res.data['plan'] == 'PRO'
        assert create_res.data['activo'] is True

        admin_creado = Usuarios.objects.get(nombre_usuario='admin.horizonte')
        assert admin_creado.rol == 'ADMINISTRADOR'
        assert admin_creado.institucion_id == nueva_inst_id

        # Agregar un alumno y un profesor para verificar métricas globales
        Alumnos.objects.create(
            primer_nombre='Ana',
            primer_apellido='Pérez',
            tipo_documento_identidad='V',
            numero_documento_identidad='V-88000001',
            fecha_nacimiento=timezone.now().date(),
            genero='Femenino',
            fecha_inscripcion_inicial=timezone.now().date(),
            estatus_general='Activo',
            institucion_id=nueva_inst_id,
        )
        Profesores.objects.create(
            primer_nombre='Carlos',
            primer_apellido='Gómez',
            cedula='V-77000001',
            cargo='Docente',
            institucion_id=nueva_inst_id,
        )

        # 2. Listar instituciones con métricas
        list_res = client.get('/api/core/saas/instituciones/')
        assert list_res.status_code == status.HTTP_200_OK
        item = next(i for i in list_res.data if i['id_institucion'] == nueva_inst_id)
        assert item['total_alumnos'] == 1
        assert item['total_personal'] == 1

        # Verificar que el admin nuevo puede iniciar sesión mientras está activa
        admin_client = APIClient()
        admin_login_ok = _login(admin_client, 'admin.horizonte', 'ClaveSegura-2026!')
        assert admin_login_ok.status_code == status.HTTP_200_OK

        # 3. Suspender la institución (activo=False)
        patch_res = client.patch(
            f'/api/core/saas/instituciones/{nueva_inst_id}/',
            {'activo': False, 'plan': 'SUSPENDIDO'},
            format='json',
        )
        assert patch_res.status_code == status.HTTP_200_OK
        assert patch_res.data['activo'] is False
        assert patch_res.data['plan'] == 'SUSPENDIDO'

        # 4. Confirmar que el admin de la escuela suspendida ya no puede iniciar sesión
        admin_login_blocked = _login(admin_client, 'admin.horizonte', 'ClaveSegura-2026!')
        assert admin_login_blocked.status_code == status.HTTP_400_BAD_REQUEST
        assert 'suspendido' in str(admin_login_blocked.data).lower()
