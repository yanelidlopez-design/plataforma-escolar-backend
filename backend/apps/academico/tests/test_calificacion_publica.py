"""
Tests para el módulo de Calificación Pública Enlace.

Cubren:
  1. GET /api/core/calificacion-publica/ autenticado como admin (vacío y con registros).
  2. POST /api/core/calificacion-publica/ autenticado como admin.
  3. Rechazo sin autenticación (401).
  4. Enrutamiento correcto de /api/core/calificacion-publica/publico/estudiantes/.
"""

from datetime import date, timedelta
import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.academico.models import (
    Alumnos,
    GruposAcademicos,
    Inscripciones,
    PeriodoCalificacion,
)
from apps.core.models import (
    CalificacionPublicaEnlace,
    GradosAcademicos,
    NivelesEducativos,
    PeriodosAcademicos,
    Secciones,
    Turnos,
    Usuarios,
)


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def admin_user(tablas_legacy):
    return Usuarios.objects.create(
        nombre_usuario='admin_calif_pub',
        clave_hash='pbkdf2_sha256$260000$test$testhash',
        email='admin_calif_pub@test.com',
        rol='admin',
        activo=True,
    )


@pytest.mark.django_db
class TestCalificacionPublicaEnlaceAdmin:
    """Endpoints administrativos para enlaces de calificación pública."""

    def test_listar_enlaces_vacio_retorna_200(self, api_client, admin_user):
        """GET /api/core/calificacion-publica/ autenticado (sin registros) -> 200 OK []."""
        api_client.force_authenticate(user=admin_user)
        response = api_client.get('/api/core/calificacion-publica/')
        assert response.status_code == status.HTTP_200_OK  # nosec B101
        assert response.data == []  # nosec B101

    def test_listar_enlaces_con_registros_retorna_200(self, api_client, admin_user):
        """GET /api/core/calificacion-publica/ autenticado (con registros) -> 200 OK."""
        enlace = CalificacionPublicaEnlace.objects.create(
            activo=True,
            lapso_permitido=1,
        )
        api_client.force_authenticate(user=admin_user)
        response = api_client.get('/api/core/calificacion-publica/')
        assert response.status_code == status.HTTP_200_OK  # nosec B101
        assert len(response.data) == 1  # nosec B101
        assert response.data[0]['token_acceso'] == enlace.token_acceso  # nosec B101
        assert response.data[0]['lapso_permitido'] == 1  # nosec B101
        assert response.data[0]['activo'] is True  # nosec B101

    def test_crear_enlace_calificacion_publica(self, api_client, admin_user):
        """POST /api/core/calificacion-publica/ -> 201 Created con token autogenerado."""
        api_client.force_authenticate(user=admin_user)
        response = api_client.post(
            '/api/core/calificacion-publica/',
            {'activo': True, 'lapso_permitido': 2},
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED  # nosec B101
        assert response.data['activo'] is True  # nosec B101
        assert response.data['lapso_permitido'] == 2  # nosec B101
        assert response.data['token_acceso']  # nosec B101

    def test_listar_enlaces_sin_autenticar_retorna_401(self, api_client):
        """GET /api/core/calificacion-publica/ sin JWT -> 401."""
        response = api_client.get('/api/core/calificacion-publica/')
        assert response.status_code == status.HTTP_401_UNAUTHORIZED  # nosec B101


@pytest.mark.django_db
class TestCalificacionPublicaRutas:
    """Verifica el enrutamiento de los endpoints públicos de calificación."""

    def test_ruta_publica_estudiantes_no_es_capturada_como_token(self, api_client):
        """GET /api/core/calificacion-publica/publico/estudiantes/ llega a la vista correcta."""
        response = api_client.get('/api/core/calificacion-publica/publico/estudiantes/')
        assert response.status_code == status.HTTP_400_BAD_REQUEST  # nosec B101
        assert 'Token de acceso requerido' in response.data['detail']  # nosec B101


@pytest.fixture
def tablas_grupos_calificacion(transactional_db):
    """Crea tablas legacy académicas y las elimina al terminar el test."""
    modelos_academicos = [
        PeriodosAcademicos,
        NivelesEducativos,
        Secciones,
        Turnos,
        GradosAcademicos,
        GruposAcademicos,
        Inscripciones,
    ]
    existentes = connection.introspection.table_names()
    creadas = []
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_keys = OFF')  # nosec B608
    try:
        with connection.schema_editor() as schema_editor:
            for modelo in modelos_academicos:
                if modelo._meta.db_table not in existentes:
                    schema_editor.create_model(modelo)
                    creadas.append(modelo)
    finally:
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_keys = ON')  # nosec B608

    yield

    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_keys = OFF')  # nosec B608
    try:
        with connection.schema_editor() as schema_editor:
            for modelo in reversed(creadas):
                if modelo._meta.db_table in connection.introspection.table_names():
                    schema_editor.delete_model(modelo)
    finally:
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_keys = ON')  # nosec B608


@pytest.fixture
def contexto_grupo_calificacion(tablas_legacy, tablas_grupos_calificacion):
    """Crea un grupo activo con un alumno inscrito y un período de calificación."""
    nivel = NivelesEducativos.objects.create(nombre_nivel='Primaria')
    turno = Turnos.objects.create(nombre_turno='Mañana')
    grado = GradosAcademicos.objects.create(nombre_grado='Primer Grado', id_nivel=nivel, orden=1)
    seccion = Secciones.objects.create(nombre_seccion='A')
    periodo_acad, _ = PeriodosAcademicos.objects.get_or_create(
        codigo_periodo='2025-2026-CALIF',
        defaults={
            'nombre_periodo': 'Año Escolar 2025-2026',
            'fecha_inicio': date(2025, 9, 15),
            'fecha_fin': date(2026, 7, 15),
            'activo': True,
        },
    )
    grupo = GruposAcademicos.objects.create(
        grado=grado,
        seccion=seccion,
        turno=turno,
        periodo=periodo_acad,
        nivel=nivel,
    )
    alumno = Alumnos.objects.create(
        primer_nombre='María',
        primer_apellido='González',
        cedula_escolar='CE-CALIF-001',
        fecha_nacimiento=date(2018, 5, 10),
        genero='F',
        fecha_inscripcion_inicial=date(2025, 9, 16),
    )
    Inscripciones.objects.create(
        alumno=alumno,
        grupo=grupo,
        fecha_inscripcion=timezone.now(),
        estado_inscripcion='Activa',
    )
    periodo_calificacion = PeriodoCalificacion.objects.create(
        numero_periodo=1,
        fecha_limite=timezone.now() + timedelta(days=30),
        activo_manual=True,
    )
    enlace = CalificacionPublicaEnlace.objects.create(
        activo=True,
        lapso_permitido=1,
    )
    return {
        'enlace': enlace,
        'grupo': grupo,
        'grado': grado,
        'seccion': seccion,
        'alumno': alumno,
        'periodo_calificacion': periodo_calificacion,
    }


@pytest.mark.django_db
class TestCalificacionPublicaCriterios:
    """Pruebas para creación y consulta pública de criterios cualitativos."""

    def test_listado_nomina_usa_numero_constante_de_consultas(
        self, api_client, contexto_grupo_calificacion
    ):
        ctx = contexto_grupo_calificacion
        url = '/api/core/calificacion-publica/publico/estudiantes/'
        params = {
            'token': ctx['enlace'].token_acceso,
            'grado': ctx['grado'].id_grado,
            'seccion': ctx['seccion'].id_seccion,
            'lapso': 1,
        }

        with CaptureQueriesContext(connection) as consultas_un_alumno:
            respuesta_un_alumno = api_client.get(url, params)
        assert respuesta_un_alumno.status_code == status.HTTP_200_OK  # nosec B101

        for numero in range(2, 7):
            alumno = Alumnos.objects.create(
                primer_nombre=f'Estudiante {numero}',
                primer_apellido='Prueba',
                tipo_documento_identidad='V',
                numero_documento_identidad=f'CI-CALIF-{numero:03d}',
                cedula_escolar=f'CE-CALIF-{numero:03d}',
                fecha_nacimiento=date(2018, 5, 10),
                genero='F',
                fecha_inscripcion_inicial=date(2025, 9, 16),
                estatus_general='Activo',
            )
            Inscripciones.objects.create(
                alumno=alumno,
                grupo=ctx['grupo'],
                fecha_inscripcion=timezone.now(),
                estado_inscripcion='Activa',
            )

        with CaptureQueriesContext(connection) as consultas_seis_alumnos:
            respuesta_seis_alumnos = api_client.get(url, params)
        assert respuesta_seis_alumnos.status_code == status.HTTP_200_OK  # nosec B101
        assert len(respuesta_seis_alumnos.data['estudiantes']) == 6  # nosec B101
        assert len(consultas_seis_alumnos) == len(consultas_un_alumno)  # nosec B101

    def test_guardado_publico_rechaza_lotes_mayores_a_cien_alumnos(self, api_client):
        response = api_client.post(
            '/api/core/calificacion-publica/guardar/',
            {
                'token': 'token-no-consultado-por-lote-invalido',
                'grado': '1',
                'seccion': '1',
                'lapso': 1,
                'alumnos_evaluaciones': [{} for _ in range(101)],
            },
            format='json',
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST  # nosec B101
        assert 'alumnos_evaluaciones' in response.data  # nosec B101

    def test_crear_criterio_publico_y_listar_en_estudiantes(
        self, api_client, contexto_grupo_calificacion
    ):
        ctx = contexto_grupo_calificacion
        token = ctx['enlace'].token_acceso

        # 1. Inicialmente 0 criterios
        resp_ini = api_client.get(
            '/api/core/calificacion-publica/publico/estudiantes/',
            {
                'token': token,
                'grado': ctx['grado'].id_grado,
                'seccion': ctx['seccion'].id_seccion,
                'lapso': 1,
            },
        )
        assert resp_ini.status_code == status.HTTP_200_OK  # nosec B101
        assert resp_ini.data['criterios'] == []  # nosec B101
        assert len(resp_ini.data['estudiantes']) == 1  # nosec B101

        # 2. Crear criterio cualitativo vía endpoint público
        resp_create = api_client.post(
            '/api/core/calificacion-publica/criterios/crear/',
            {
                'token': token,
                'grado': ctx['grado'].id_grado,
                'seccion': ctx['seccion'].id_seccion,
                'lapso': 1,
                'materia_nombre': 'Matemática',
                'descripcion_criterio': 'Resuelve operaciones básicas de fracciones',
            },
            format='json',
        )
        assert resp_create.status_code == status.HTTP_201_CREATED  # nosec B101
        assert resp_create.data['id']  # nosec B101
        assert resp_create.data['materia_nombre'] == 'Matemática'  # nosec B101
        assert (
            resp_create.data['descripcion_criterio']
            == 'Resuelve operaciones básicas de fracciones'
        )  # nosec B101

        # 3. Verificar que ahora aparece en GET /publico/estudiantes/
        resp_fin = api_client.get(
            '/api/core/calificacion-publica/publico/estudiantes/',
            {
                'token': token,
                'grado': ctx['grado'].id_grado,
                'seccion': ctx['seccion'].id_seccion,
                'lapso': 1,
            },
        )
        assert resp_fin.status_code == status.HTTP_200_OK  # nosec B101
        assert len(resp_fin.data['criterios']) == 1  # nosec B101
        assert resp_fin.data['criterios'][0]['id'] == resp_create.data['id']  # nosec B101

    def test_crear_criterio_respeta_lapso_permitido(
        self, api_client, contexto_grupo_calificacion
    ):
        ctx = contexto_grupo_calificacion
        resp = api_client.post(
            '/api/core/calificacion-publica/criterios/crear/',
            {
                'token': ctx['enlace'].token_acceso,
                'grado': ctx['grado'].id_grado,
                'seccion': ctx['seccion'].id_seccion,
                'lapso': 2,
                'descripcion_criterio': 'Criterio de otro lapso',
            },
            format='json',
        )
        assert resp.status_code == status.HTTP_400_BAD_REQUEST  # nosec B101
        assert resp.data['lapso_permitido'] == 1  # nosec B101

    def test_endpoints_publicos_rechazan_periodo_cerrado(
        self, api_client, contexto_grupo_calificacion
    ):
        ctx = contexto_grupo_calificacion
        ctx['periodo_calificacion'].activo_manual = False
        ctx['periodo_calificacion'].save(update_fields=['activo_manual'])
        token = ctx['enlace'].token_acceso

        respuesta_token = api_client.get(
            f'/api/core/calificacion-publica/publico/{token}/'
        )
        respuesta_estudiantes = api_client.get(
            '/api/core/calificacion-publica/publico/estudiantes/',
            {
                'token': token,
                'grado': ctx['grado'].id_grado,
                'seccion': ctx['seccion'].id_seccion,
                'lapso': 1,
            },
        )
        respuesta_criterio = api_client.post(
            '/api/core/calificacion-publica/criterios/crear/',
            {
                'token': token,
                'grado': ctx['grado'].id_grado,
                'seccion': ctx['seccion'].id_seccion,
                'lapso': 1,
                'descripcion_criterio': 'No debe crearse con el lapso cerrado',
            },
            format='json',
        )
        respuesta_guardado = api_client.post(
            '/api/core/calificacion-publica/guardar/',
            {
                'token': token,
                'grado': str(ctx['grado'].id_grado),
                'seccion': str(ctx['seccion'].id_seccion),
                'lapso': 1,
                'alumnos_evaluaciones': [],
            },
            format='json',
        )

        for respuesta in (
            respuesta_token,
            respuesta_estudiantes,
            respuesta_criterio,
            respuesta_guardado,
        ):
            assert respuesta.status_code == status.HTTP_403_FORBIDDEN  # nosec B101
            assert 'cerrado' in respuesta.data['detail'].lower()  # nosec B101

    @pytest.mark.parametrize(
        ('nivel_nombre', 'grado_nombre'),
        [
            ('Educación Inicial', 'Transición'),
            ('Primaria', 'Preescolar 3'),
        ],
    )
    def test_endpoints_publicos_rechazan_inicial_y_preescolar(
        self, api_client, contexto_grupo_calificacion, nivel_nombre, grado_nombre
    ):
        ctx = contexto_grupo_calificacion
        ctx['grupo'].nivel.nombre_nivel = nivel_nombre
        ctx['grupo'].nivel.save(update_fields=['nombre_nivel'])
        ctx['grado'].nombre_grado = grado_nombre
        ctx['grado'].save(update_fields=['nombre_grado'])
        token = ctx['enlace'].token_acceso

        respuesta_token = api_client.get(
            f'/api/core/calificacion-publica/publico/{token}/'
        )
        respuesta_estudiantes = api_client.get(
            '/api/core/calificacion-publica/publico/estudiantes/',
            {
                'token': token,
                'grado': ctx['grado'].id_grado,
                'seccion': ctx['seccion'].id_seccion,
                'lapso': 1,
            },
        )
        respuesta_criterio = api_client.post(
            '/api/core/calificacion-publica/criterios/crear/',
            {
                'token': token,
                'grado': ctx['grado'].id_grado,
                'seccion': ctx['seccion'].id_seccion,
                'lapso': 1,
                'descripcion_criterio': 'No debe crearse para Inicial',
            },
            format='json',
        )
        respuesta_guardado = api_client.post(
            '/api/core/calificacion-publica/guardar/',
            {
                'token': token,
                'grado': str(ctx['grado'].id_grado),
                'seccion': str(ctx['seccion'].id_seccion),
                'lapso': 1,
                'alumnos_evaluaciones': [],
            },
            format='json',
        )

        assert respuesta_token.status_code == status.HTTP_200_OK  # nosec B101
        assert respuesta_token.data['grados_disponibles'] == []  # nosec B101
        assert respuesta_token.data['criterios_por_grado'] == []  # nosec B101
        for respuesta in (
            respuesta_estudiantes,
            respuesta_criterio,
            respuesta_guardado,
        ):
            assert respuesta.status_code == status.HTTP_400_BAD_REQUEST  # nosec B101
            assert 'preescolar' in respuesta.data['detail'].lower()  # nosec B101
