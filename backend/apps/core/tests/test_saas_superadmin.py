"""Pruebas unitarias para la API SaaS de SuperAdmin (Fase 3A)."""

import pytest
from django.db import connection
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.academico.models import (
    Alumnos,
    Asistencias,
    Calificaciones,
    GruposAcademicos,
    Inscripciones,
)
from apps.core.models import GradosAcademicos, Institucion, Usuarios
from apps.core.services.catalogo_escolar import asegurar_catalogos_base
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


@pytest.fixture
def tablas_dashboard(tablas_legacy, transactional_db):
    if Asistencias._meta.db_table not in connection.introspection.table_names():
        with connection.schema_editor() as schema_editor:
            schema_editor.create_model(Asistencias)
    yield
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_keys = OFF')
        cursor.execute('DELETE FROM "asistencias"')
        cursor.execute('PRAGMA foreign_keys = ON')


@pytest.fixture
def tablas_eliminacion(tablas_legacy, transactional_db):
    with connection.schema_editor() as schema_editor:
        existentes = set(connection.introspection.table_names())
        for modelo in (Asistencias, Calificaciones):
            if modelo._meta.db_table not in existentes:
                schema_editor.create_model(modelo)
    yield


@pytest.mark.django_db
class TestSaasSuperAdminAPI:
    """Valida permisos, creación atómica y suspensión de instituciones SaaS."""

    def test_eliminar_institucion_principal_rechazada(self, tablas_eliminacion):
        inst_root, _ = Institucion.objects.get_or_create(
            pk=1,
            defaults={'nombre': 'Plataforma Principal', 'activo': True, 'plan': 'ENTERPRISE'},
        )
        _crear_usuario(
            'dueno.delete',
            'dueno.delete@gaae.test',
            'ClaveSegura-2026!',
            rol='SUPERADMIN',
            institucion=inst_root,
        )
        client = APIClient()
        login_res = _login(client, 'dueno.delete', 'ClaveSegura-2026!')
        assert login_res.status_code == status.HTTP_200_OK
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {login_res.data["access"]}')

        response = client.delete('/api/core/saas/instituciones/1/')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert Institucion.objects.filter(pk=1).exists()

    def test_eliminar_institucion_secundaria_limpia_datos(self, tablas_eliminacion):
        inst_root, _ = Institucion.objects.get_or_create(
            pk=1,
            defaults={'nombre': 'Plataforma Principal', 'activo': True, 'plan': 'ENTERPRISE'},
        )
        inst_secundaria = Institucion.objects.create(
            nombre='Colegio Secundario',
            activo=True,
            plan='ESTANDAR',
        )
        _crear_usuario(
            'dueno.delete2',
            'dueno.delete2@gaae.test',
            'ClaveSegura-2026!',
            rol='SUPERADMIN',
            institucion=inst_root,
        )
        _crear_usuario(
            'admin.secundaria',
            'admin.secundaria@colegio.test',
            'ClaveSegura-2026!',
            rol='ADMINISTRADOR',
            institucion=inst_secundaria,
        )
        Alumnos.objects.create(
            institucion=inst_secundaria,
            primer_nombre='Alumno',
            primer_apellido='Secundario',
            tipo_documento_identidad='V',
            numero_documento_identidad='V-DELETE-001',
            fecha_nacimiento=timezone.localdate(),
            genero='Masculino',
            fecha_inscripcion_inicial=timezone.localdate(),
            estatus_general='Activo',
        )

        client = APIClient()
        login_res = _login(client, 'dueno.delete2', 'ClaveSegura-2026!')
        assert login_res.status_code == status.HTTP_200_OK
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {login_res.data["access"]}')

        response = client.delete(
            f'/api/core/saas/instituciones/{inst_secundaria.pk}/'
        )
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not Institucion.objects.filter(pk=inst_secundaria.pk).exists()
        assert not Usuarios.objects.filter(institucion_id=inst_secundaria.pk).exists()
        assert not Alumnos.objects.filter(institucion_id=inst_secundaria.pk).exists()

    def test_dashboard_institucion2_aislado_de_datos_institucion1(self, tablas_dashboard):
        inst1, _ = Institucion.objects.get_or_create(
            pk=1,
            defaults={'nombre': 'Colegio Uno', 'activo': True, 'plan': 'ESTANDAR'},
        )
        inst2 = Institucion.objects.create(
            nombre='Colegio Dos',
            activo=True,
            plan='ESTANDAR',
        )
        asegurar_catalogos_base(institucion_id=inst1.pk)
        grupo = GruposAcademicos.objects.filter(institucion_id=inst1.pk).first()
        assert grupo is not None

        alumno = Alumnos.objects.create(
            institucion=inst1,
            primer_nombre='Alumno',
            primer_apellido='Institucion Uno',
            tipo_documento_identidad='V',
            numero_documento_identidad='V-DASH-001',
            fecha_nacimiento=timezone.localdate(),
            genero='Masculino',
            fecha_inscripcion_inicial=timezone.localdate(),
            estatus_general='Activo',
        )
        Profesores.objects.create(
            institucion=inst1,
            primer_nombre='Personal',
            primer_apellido='Institucion Uno',
            cedula='V-PERS-DASH-001',
            cargo='Profesor',
        )
        inscripcion = Inscripciones.objects.create(
            alumno=alumno,
            grupo=grupo,
            estado_inscripcion='Activa',
        )
        Asistencias.objects.create(
            fecha=timezone.localdate(),
            alumno=alumno,
            grupo=grupo,
            estado='P',
        )

        _crear_usuario(
            'admin.dashboard.inst2',
            'admin.dashboard.inst2@colegio.test',
            'ClaveSegura-2026!',
            rol='ADMINISTRADOR',
            institucion=inst2,
        )
        client = APIClient()
        login_res = _login(client, 'admin.dashboard.inst2', 'ClaveSegura-2026!')
        assert login_res.status_code == status.HTTP_200_OK
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {login_res.data["access"]}')

        response = client.get('/api/academico/dashboard/estadisticas/')
        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            'alumnos_registrados': 0,
            'personal_registrado': 0,
            'asistencias_hoy': 0,
            'inscripciones_activas': 0,
        }
        assert inscripcion.pk

    def test_creacion_escuela_media_general_genera_catalogo_seleccionado(self, tablas_legacy):
        inst_root = Institucion.objects.create(nombre='Plataforma GAAE', activo=True, plan='ENTERPRISE')
        _crear_usuario(
            'dueno.catalogo',
            'dueno.catalogo@gaae.test',
            'ClaveSegura-2026!',
            rol='SUPERADMIN',
            institucion=inst_root,
        )

        client = APIClient()
        login_res = _login(client, 'dueno.catalogo', 'ClaveSegura-2026!')
        assert login_res.status_code == status.HTTP_200_OK
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {login_res.data["access"]}')

        create_res = client.post(
            '/api/core/saas/instituciones/',
            {
                'nombre': 'U.E. Solo Media',
                'admin_nombre_usuario': 'admin.media',
                'admin_email': 'admin.media@colegio.test',
                'admin_password': 'ClaveSegura-2026!',
                'niveles': ['Media General'],
                'secciones': ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'],
                'periodo_inicial': '2026-2027',
            },
            format='json',
        )
        assert create_res.status_code == status.HTTP_201_CREATED
        nueva_inst_id = create_res.data['id_institucion']

        grados = GradosAcademicos.objects.filter(institucion_id=nueva_inst_id)
        assert grados.count() == 5
        assert set(grados.values_list('nombre_grado', flat=True)) == {
            '7mo Grado (1er Año)',
            '8vo Grado (2do Año)',
            '9no Grado (3er Año)',
            '1ro Diversificado (4to Año)',
            '2do Diversificado (5to Año)',
        }
        assert GruposAcademicos.objects.filter(institucion_id=nueva_inst_id).count() == 40
        assert set(
            GruposAcademicos.objects.filter(institucion_id=nueva_inst_id)
            .values_list('seccion__nombre_seccion', flat=True)
        ) == {'A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'}

    def test_creacion_escuela_con_niveles_y_secciones_personalizadas(self, tablas_legacy):
        inst_root = Institucion.objects.create(nombre='Plataforma GAAE', activo=True, plan='ENTERPRISE')
        _crear_usuario(
            'dueno.catalogo.personalizado',
            'dueno.catalogo.personalizado@gaae.test',
            'ClaveSegura-2026!',
            rol='SUPERADMIN',
            institucion=inst_root,
        )

        client = APIClient()
        login_res = _login(client, 'dueno.catalogo.personalizado', 'ClaveSegura-2026!')
        assert login_res.status_code == status.HTTP_200_OK
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {login_res.data["access"]}')

        create_res = client.post(
            '/api/core/saas/instituciones/',
            {
                'nombre': 'U.E. Estructura Personalizada',
                'admin_nombre_usuario': 'admin.personalizado',
                'admin_email': 'admin.personalizado@colegio.test',
                'admin_password': 'ClaveSegura-2026!',
                'niveles': ['Preescolar', 'Primaria'],
                'secciones': ['A', 'C', 'I', 'J'],
                'periodo_inicial': '2027-2028',
            },
            format='json',
        )
        assert create_res.status_code == status.HTTP_201_CREATED
        nueva_inst_id = create_res.data['id_institucion']

        grados = GradosAcademicos.objects.filter(institucion_id=nueva_inst_id)
        assert grados.count() == 9
        assert set(grados.values_list('nombre_grado', flat=True)) == {
            'Inicial 1',
            'Inicial 2',
            'Inicial 3',
            '1er Grado',
            '2do Grado',
            '3er Grado',
            '4to Grado',
            '5to Grado',
            '6to Grado',
        }

        grupos = GruposAcademicos.objects.filter(institucion_id=nueva_inst_id)
        assert grupos.count() == 36
        assert set(grupos.values_list('seccion__nombre_seccion', flat=True)) == {'A', 'C', 'I', 'J'}

    @override_settings(EMAIL_HOST_USER='', EMAIL_WEBHOOK_URL='')
    def test_buzon_solo_superadmin_puede_listar(self, tablas_legacy):
        inst = Institucion.objects.create(nombre='Colegio Buzón', activo=True, plan='ESTANDAR')
        _crear_usuario(
            'admin.buzon',
            'admin.buzon@colegio.test',
            'ClaveSegura-2026!',
            rol='ADMINISTRADOR',
            institucion=inst,
        )
        _crear_usuario(
            'dueno.buzon',
            'dueno.buzon@gaae.test',
            'ClaveSegura-2026!',
            rol='SUPERADMIN',
            institucion=inst,
        )

        admin_client = APIClient()
        admin_login = _login(admin_client, 'admin.buzon', 'ClaveSegura-2026!')
        assert admin_login.status_code == status.HTTP_200_OK
        admin_client.credentials(HTTP_AUTHORIZATION=f'Bearer {admin_login.data["access"]}')
        assert admin_client.get('/api/core/buzon/').status_code == status.HTTP_403_FORBIDDEN

        superadmin_client = APIClient()
        superadmin_login = _login(superadmin_client, 'dueno.buzon', 'ClaveSegura-2026!')
        assert superadmin_login.status_code == status.HTTP_200_OK
        superadmin_client.credentials(HTTP_AUTHORIZATION=f'Bearer {superadmin_login.data["access"]}')
        assert superadmin_client.get('/api/core/buzon/').status_code == status.HTTP_200_OK

        public_client = APIClient(REMOTE_ADDR='192.0.2.60')
        public_post = public_client.post(
            '/api/core/buzon/',
            {
                'tipo': 'SUGERENCIA',
                'asunto': 'Reporte público',
                'descripcion': 'Debe seguir disponible para usuarios de cualquier escuela.',
            },
            format='json',
        )
        assert public_post.status_code == status.HTTP_201_CREATED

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
