"""
Pruebas de aislamiento multi-tenant (SaaS).

Valida que:
1. El token JWT incluye institucion_id, institucion_nombre y es_superadmin.
2. Si Institucion.activo = False, el login devuelve error de suspensión.
3. Un usuario de la Institución 1 NO puede listar ni ver alumnos ni personal
   creados en la Institución 2 (aislamiento estricto).
"""

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.core.models import Institucion, Usuarios, NivelesEducativos, Turnos, Secciones, GradosAcademicos, PeriodosAcademicos
from apps.academico.models import Alumnos, GruposAcademicos, Inscripciones
from apps.personal.models import Profesores


def _crear_institucion(pk, nombre, activo=True):
    inst, _ = Institucion.objects.get_or_create(
        pk=pk,
        defaults={'nombre': nombre, 'activo': activo, 'plan': 'ESTANDAR'},
    )
    if inst.nombre != nombre or inst.activo != activo:
        inst.nombre = nombre
        inst.activo = activo
        inst.save()
    return inst


def _crear_usuario(nombre_usuario, email, password, rol='profesor', institucion=None, activo=True):
    usuario = Usuarios.objects.create(
        nombre_usuario=nombre_usuario,
        email=email,
        clave_hash='placeholder',
        rol=rol,
        activo=activo,
        institucion=institucion,
    )
    usuario.set_password(password)
    usuario.save(update_fields=['clave_hash'])
    return usuario


def _login(client, nombre_usuario, password):
    response = client.post(
        '/api/core/token/',
        {'nombre_usuario': nombre_usuario, 'password': password},
        format='json',
    )
    return response


def _get_token_claims(access_token_str):
    token = AccessToken(access_token_str)
    return {
        'institucion_id': token.get('institucion_id'),
        'institucion_nombre': token.get('institucion_nombre'),
        'es_superadmin': token.get('es_superadmin'),
        'rol': token.get('rol'),
        'user_id': token.get('user_id'),
    }


@pytest.mark.django_db
class TestJWTInstitutionalClaims:
    """El token JWT debe incluir claims de institución."""

    def test_token_incluye_claims_institucion(self, tablas_legacy):
        inst = _crear_institucion(10, 'Colegio San José', activo=True)
        usuario = _crear_usuario(
            'profesor.sj', 'profesor@sj.test', 'ClaveSegura-2026!',
            rol='profesor', institucion=inst,
        )
        client = APIClient()
        response = _login(client, 'profesor.sj', 'ClaveSegura-2026!')
        assert response.status_code == status.HTTP_200_OK

        claims = _get_token_claims(response.data['access'])
        assert claims['institucion_id'] == 10
        assert claims['institucion_nombre'] == 'Colegio San José'
        assert claims['es_superadmin'] is False
        assert claims['rol'] == 'profesor'

        # También en el cuerpo de la respuesta
        assert response.data['user']['institucion_id'] == 10
        assert response.data['user']['institucion_nombre'] == 'Colegio San José'
        assert response.data['user']['es_superadmin'] is False

    def test_token_superadmin_tiene_claims(self, tablas_legacy):
        inst = _crear_institucion(20, 'Super Colegio', activo=True)
        usuario = _crear_usuario(
            'super.sj', 'super@sj.test', 'ClaveSegura-2026!',
            rol='SUPERADMIN', institucion=inst,
        )
        client = APIClient()
        response = _login(client, 'super.sj', 'ClaveSegura-2026!')
        assert response.status_code == status.HTTP_200_OK

        claims = _get_token_claims(response.data['access'])
        assert claims['es_superadmin'] is True


@pytest.mark.django_db
class TestInstitucionSuspendida:
    """Si Institucion.activo = False, el login debe rechazar el acceso."""

    def test_login_rechaza_institucion_suspendida(self, tablas_legacy):
        inst = _crear_institucion(30, 'Colegio Suspendido', activo=False)
        usuario = _crear_usuario(
            'profesor.susp', 'profesor@susp.test', 'ClaveSegura-2026!',
            rol='profesor', institucion=inst,
        )
        client = APIClient()
        response = _login(client, 'profesor.susp', 'ClaveSegura-2026!')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'suspendido' in str(response.data).lower()

    def test_superadmin_puede_entrar_a_institucion_suspendida(self, tablas_legacy):
        inst = _crear_institucion(40, 'Colegio Suspendido Admin', activo=False)
        usuario = _crear_usuario(
            'super.susp', 'super@susp.test', 'ClaveSegura-2026!',
            rol='SUPERADMIN', institucion=inst,
        )
        client = APIClient()
        response = _login(client, 'super.susp', 'ClaveSegura-2026!')
        assert response.status_code == status.HTTP_200_OK

    def test_usuario_sin_institucion_usa_id_1_por_defecto(self, tablas_legacy):
        """Usuario legacy sin institución asignada usa institucion_id=1."""
        _crear_institucion(1, 'Institución Predeterminada', activo=True)
        usuario = _crear_usuario(
            'legacy.user', 'legacy@test.test', 'ClaveSegura-2026!',
            rol='profesor', institucion=None,
        )
        client = APIClient()
        response = _login(client, 'legacy.user', 'ClaveSegura-2026!')
        assert response.status_code == status.HTTP_200_OK

        claims = _get_token_claims(response.data['access'])
        assert claims['institucion_id'] == 1
        assert response.data['user']['es_superadmin'] is False


@pytest.mark.django_db
class TestAislamientoInstitucional:
    """Usuario de Institución 1 no puede ver datos de Institución 2."""

    def _setup_ambiente_dos_instituciones(self, tablas_legacy):
        inst1 = _crear_institucion(100, 'Institución A', activo=True)
        inst2 = _crear_institucion(200, 'Institución B', activo=True)

        usuario_a = _crear_usuario(
            'prof.a', 'prof.a@a.test', 'ClaveSegura-2026!',
            rol='profesor', institucion=inst1,
        )
        usuario_b = _crear_usuario(
            'prof.b', 'prof.b@b.test', 'ClaveSegura-2026!',
            rol='profesor', institucion=inst2,
        )

        periodo = PeriodosAcademicos.objects.create(
            codigo_periodo='2025-2026',
            nombre_periodo='2025-2026',
            fecha_inicio=timezone.now().date(),
            fecha_fin=timezone.now().date() + timezone.timedelta(days=365),
            activo=True,
        )

        nivel = NivelesEducativos.objects.create(nombre_nivel='Primaria')
        turno = Turnos.objects.create(nombre_turno='Mañana')
        seccion = Secciones.objects.create(nombre_seccion='A')
        grado_academico = GradosAcademicos.objects.create(
            id_nivel=nivel,
            nombre_grado='Primero',
            orden=1,
            institucion=inst1,
        )
        grupo = GruposAcademicos.objects.create(
            periodo=periodo,
            nivel=nivel,
            grado=grado_academico,
            seccion=seccion,
            turno=turno,
            institucion=inst1,
        )

        alumno_a = Alumnos.objects.create(
            id_usuario=usuario_a,
            primer_nombre='Alumno',
            primer_apellido='A',
            tipo_documento_identidad='V',
            numero_documento_identidad='V-10000001',
            fecha_nacimiento=timezone.now().date(),
            genero='Masculino',
            fecha_inscripcion_inicial=timezone.now().date(),
            estatus_general='Activo',
            institucion=inst1,
        )

        alumno_b = Alumnos.objects.create(
            id_usuario=usuario_b,
            primer_nombre='Alumno',
            primer_apellido='B',
            tipo_documento_identidad='V',
            numero_documento_identidad='V-20000001',
            fecha_nacimiento=timezone.now().date(),
            genero='Femenino',
            fecha_inscripcion_inicial=timezone.now().date(),
            estatus_general='Activo',
            institucion=inst2,
        )

        Inscripciones.objects.create(
            alumno=alumno_a,
            grupo=grupo,
            estado_inscripcion='Activa',
        )
        Inscripciones.objects.create(
            alumno=alumno_b,
            grupo=grupo,
            estado_inscripcion='Activa',
        )

        return {
            'inst1': inst1,
            'inst2': inst2,
            'usuario_a': usuario_a,
            'usuario_b': usuario_b,
            'alumno_a': alumno_a,
            'alumno_b': alumno_b,
            'grupo': grupo,
        }

    def test_usuario_inst1_no_ve_alumnos_de_inst2(self, tablas_legacy):
        datos = self._setup_ambiente_dos_instituciones(tablas_legacy)
        client = APIClient()
        response = _login(client, 'prof.a', 'ClaveSegura-2026!')
        assert response.status_code == status.HTTP_200_OK
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {response.data["access"]}')

        response = client.get('/api/academico/alumnos/')
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        results = data.get('results', data if isinstance(data, list) else [])
        ids_alumnos = {a['id_alumno'] for a in results}
        assert datos['alumno_a'].id_alumno in ids_alumnos
        assert datos['alumno_b'].id_alumno not in ids_alumnos

    def test_usuario_inst1_no_ve_personal_de_inst2(self, tablas_legacy):
        inst1 = _crear_institucion(300, 'Inst A Personal', activo=True)
        inst2 = _crear_institucion(400, 'Inst B Personal', activo=True)

        usuario_a = _crear_usuario(
            'admin.a.p', 'admin.a.p@a.test', 'ClaveSegura-2026!',
            rol='admin', institucion=inst1,
        )
        usuario_b = _crear_usuario(
            'admin.b.p', 'admin.b.p@b.test', 'ClaveSegura-2026!',
            rol='admin', institucion=inst2,
        )

        profesor_a = Profesores.objects.create(
            id_usuario=usuario_a,
            primer_nombre='Prof',
            primer_apellido='A',
            cedula='V-30000001',
            cargo='Profesor',
            institucion=inst1,
        )
        profesor_b = Profesores.objects.create(
            id_usuario=usuario_b,
            primer_nombre='Prof',
            primer_apellido='B',
            cedula='V-40000001',
            cargo='Profesor',
            institucion=inst2,
        )

        client = APIClient()
        response = _login(client, 'admin.a.p', 'ClaveSegura-2026!')
        assert response.status_code == status.HTTP_200_OK
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {response.data["access"]}')

        response = client.get('/api/personal/personal/')
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        results = data.get('results', data if isinstance(data, list) else [])
        ids_personal = {p['id_profesor'] for p in results}
        assert profesor_a.id_profesor in ids_personal
        assert profesor_b.id_profesor not in ids_personal

    def test_superadmin_ve_todos_los_alumnos(self, tablas_legacy):
        inst1 = _crear_institucion(500, 'Inst SA 1', activo=True)
        inst2 = _crear_institucion(600, 'Inst SA 2', activo=True)

        usuario_sa = _crear_usuario(
            'super.sa', 'super@sa.test', 'ClaveSegura-2026!',
            rol='SUPERADMIN', institucion=inst1,
        )

        alumno_1 = Alumnos.objects.create(
            id_usuario=usuario_sa,
            primer_nombre='A',
            primer_apellido='Uno',
            tipo_documento_identidad='V',
            numero_documento_identidad='V-50000001',
            fecha_nacimiento=timezone.now().date(),
            genero='Masculino',
            fecha_inscripcion_inicial=timezone.now().date(),
            estatus_general='Activo',
            institucion=inst1,
        )
        alumno_2 = Alumnos.objects.create(
            id_usuario=usuario_sa,
            primer_nombre='A',
            primer_apellido='Dos',
            tipo_documento_identidad='V',
            numero_documento_identidad='V-60000001',
            fecha_nacimiento=timezone.now().date(),
            genero='Femenino',
            fecha_inscripcion_inicial=timezone.now().date(),
            estatus_general='Activo',
            institucion=inst2,
        )

        client = APIClient()
        response = _login(client, 'super.sa', 'ClaveSegura-2026!')
        assert response.status_code == status.HTTP_200_OK
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {response.data["access"]}')

        response = client.get('/api/academico/alumnos/')
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        results = data.get('results', data if isinstance(data, list) else [])
        ids_todos = {a['id_alumno'] for a in results}
        assert alumno_1.id_alumno in ids_todos
        assert alumno_2.id_alumno in ids_todos

        response = client.get(f'/api/academico/alumnos/?institucion_id={inst1.pk}')
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        results = data.get('results', data if isinstance(data, list) else [])
        ids_filtrados = {a['id_alumno'] for a in results}
        assert alumno_1.id_alumno in ids_filtrados
        assert alumno_2.id_alumno not in ids_filtrados

    def test_creacion_asigna_institucion_de_usuario(self, tablas_legacy):
        inst = _crear_institucion(700, 'Inst Creación', activo=True)
        usuario = _crear_usuario(
            'prof.cr', 'prof.cr@test.test', 'ClaveSegura-2026!',
            rol='profesor', institucion=inst,
        )

        nivel = NivelesEducativos.objects.create(nombre_nivel='Primaria')
        turno = Turnos.objects.create(nombre_turno='Mañana')
        seccion = Secciones.objects.create(nombre_seccion='A')
        periodo = PeriodosAcademicos.objects.create(
            codigo_periodo='2025-2026',
            nombre_periodo='2025-2026',
            fecha_inicio=timezone.now().date(),
            fecha_fin=timezone.now().date() + timezone.timedelta(days=365),
            activo=True,
        )
        grado = GradosAcademicos.objects.create(
            id_nivel=nivel,
            nombre_grado='Primero',
            orden=1,
            institucion=inst,
        )
        grupo = GruposAcademicos.objects.create(
            periodo=periodo,
            nivel=nivel,
            grado=grado,
            seccion=seccion,
            turno=turno,
            institucion=inst,
        )

        client = APIClient()
        response = _login(client, 'prof.cr', 'ClaveSegura-2026!')
        assert response.status_code == status.HTTP_200_OK
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {response.data["access"]}')

        response = client.post(
            '/api/academico/alumnos/',
            {
                'primer_nombre': 'Nuevo',
                'primer_apellido': 'Alumno',
                'tipo_documento_identidad': 'V',
                'numero_documento_identidad': 'V-70000001',
                'fecha_nacimiento': '2015-01-01',
                'genero': 'Masculino',
                'fecha_inscripcion_inicial': '2025-09-01',
                'estatus_general': 'Activo',
            },
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED
        alumno = Alumnos.objects.get(pk=response.data['id_alumno'])
        assert alumno.institucion_id == inst.pk