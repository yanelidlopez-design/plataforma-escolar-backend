from datetime import date, datetime, time, timedelta
from types import SimpleNamespace

import pytest
from django.db import connection
from django.utils import timezone
from rest_framework.test import APIClient

from apps.academico.models import (
    Alumnos,
    Asistencias,
    ConfiguracionAsistenciaPublica,
    GruposAcademicos,
    Inscripciones,
)
from apps.core.models import (
    GradosAcademicos,
    NivelesEducativos,
    PeriodosAcademicos,
    Secciones,
    Turnos,
)


MODELOS_GRUPO_ASISTENCIA = [
    PeriodosAcademicos,
    NivelesEducativos,
    Secciones,
    Turnos,
    GradosAcademicos,
    GruposAcademicos,
    Inscripciones,
    Asistencias,
]
TABLAS_GRUPO_ASISTENCIA = [
    modelo._meta.db_table for modelo in reversed(MODELOS_GRUPO_ASISTENCIA)
]
ENDPOINTS_PII_PROTEGIDOS = [
    '/api/core/asistencia/link/',
    '/api/personal/exportar-csv/',
    '/api/personal/exportar-excel/',
    '/api/personal/exportar-pdf/',
    '/api/personal/personal/exportar-csv/',
    '/api/personal/personal/exportar-excel/',
    '/api/personal/personal/exportar-pdf/',
    '/api/academico/asistencias/exportar-csv/',
    '/api/academico/asistencias/exportar-excel/',
    '/api/academico/asistencias/exportar-pdf/',
    '/api/academico/alumnos/exportar-alumnos-csv/',
    '/api/academico/alumnos/exportar-alumnos-excel/',
    '/api/academico/alumnos/exportar-alumnos-pdf/',
    '/api/academico/inscripciones/exportar-inscripciones-csv/',
    '/api/academico/inscripciones/exportar-inscripciones-excel/',
    '/api/academico/inscripciones/exportar-inscripciones-pdf/',
    '/api/academico/inscripciones/1/pdf/',
    '/api/academico/asistencias/estadistica-mensual-pdf/',
    '/api/academico/calificaciones/informe-lapso-pdf/1/1/',
    '/api/academico/calificaciones/boleta-cualitativa-pdf/1/1/',
    '/api/academico/calificaciones/boleta-cualitativa-docx/1/1/',
    '/api/academico/calificaciones/prosecucion-final-xlsx/1/',
    '/api/academico/prosecucion/alumno/1/exportar/',
    '/api/academico/prosecucion/alumno/1/',
    '/api/academico/prosecucion/exportar-lote/',
    '/api/academico/exports/abc/',
    '/api/academico/exports/abc/descarga/',
]


@pytest.fixture
def tablas_grupo_asistencia(transactional_db, tablas_legacy):
    existentes = set(connection.introspection.table_names())
    creadas = []
    with connection.schema_editor() as schema_editor:
        for modelo in MODELOS_GRUPO_ASISTENCIA:
            if modelo._meta.db_table not in existentes:
                schema_editor.create_model(modelo)
                creadas.append(modelo)

    tablas_disponibles = existentes | {modelo._meta.db_table for modelo in creadas}

    def limpiar_tablas():
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_keys = OFF')  # nosec B608
            for tabla in TABLAS_GRUPO_ASISTENCIA:
                if tabla in tablas_disponibles:
                    cursor.execute(f'DELETE FROM "{tabla}"')  # nosec B608
            cursor.execute('PRAGMA foreign_keys = ON')  # nosec B608

    limpiar_tablas()
    yield
    limpiar_tablas()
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
def asistencia_context(tablas_grupo_asistencia, monkeypatch):
    fecha = date(2026, 11, 2)
    inicio = timezone.make_aware(datetime.combine(fecha, time(7)))
    ahora = inicio + timedelta(hours=1)
    monkeypatch.setattr('apps.core.authentication.timezone.now', lambda: ahora)

    config = ConfiguracionAsistenciaPublica.objects.create(
        fecha_dia=fecha,
        activo=True,
    )
    periodo = PeriodosAcademicos.objects.create(
        codigo_periodo='2026-2027',
        nombre_periodo='2026-2027',
        fecha_inicio=date(2026, 9, 1),
        fecha_fin=date(2027, 7, 31),
        activo=True,
    )
    periodo_inactivo = PeriodosAcademicos.objects.create(
        codigo_periodo='2025-2026',
        nombre_periodo='2025-2026',
        fecha_inicio=date(2025, 9, 1),
        fecha_fin=date(2026, 7, 31),
        activo=False,
    )
    nivel = NivelesEducativos.objects.create(nombre_nivel='Primaria')
    grado = GradosAcademicos.objects.create(
        id_nivel=nivel,
        nombre_grado='Primer Grado',
        orden=1,
    )
    seccion = Secciones.objects.create(nombre_seccion='A')
    turno = Turnos.objects.create(nombre_turno='Mañana')
    grupo = GruposAcademicos.objects.create(
        periodo=periodo,
        grado=grado,
        seccion=seccion,
        turno=turno,
    )
    otro_grupo = GruposAcademicos.objects.create(
        periodo=periodo,
        grado=grado,
        seccion=seccion,
        turno=turno,
    )
    grupo_periodo_inactivo = GruposAcademicos.objects.create(
        periodo=periodo_inactivo,
        grado=grado,
        seccion=seccion,
        turno=turno,
    )

    def crear_alumno(numero):
        return Alumnos.objects.create(
            primer_nombre=f'Alumno {numero}',
            primer_apellido='Prueba',
            tipo_documento_identidad='V',
            numero_documento_identidad=f'ASIST-{numero}',
            cedula_escolar=f'CE-ASIST-{numero}',
            fecha_nacimiento=date(2017, 1, 1),
            genero='M',
            fecha_inscripcion_inicial=date(2026, 9, 1),
            estatus_general='Activo',
        )

    alumno = crear_alumno(1)
    alumno_otro_grupo = crear_alumno(2)
    Inscripciones.objects.create(alumno=alumno, grupo=grupo, estado_inscripcion='Activa')
    Inscripciones.objects.create(
        alumno=alumno_otro_grupo,
        grupo=otro_grupo,
        estado_inscripcion='Activa',
    )

    return {
        'cliente': APIClient(),
        'config': config,
        'grupo': grupo,
        'otro_grupo': otro_grupo,
        'grupo_periodo_inactivo': grupo_periodo_inactivo,
        'alumno': alumno,
        'alumno_otro_grupo': alumno_otro_grupo,
    }


@pytest.mark.parametrize(
    ('metodo', 'url', 'payload'),
    [
        ('get', '/api/academico/asistencia-publica/grupos/', None),
        ('get', '/api/academico/asistencia-publica/alumnos/', None),
        (
            'post',
            '/api/academico/asistencia-publica/registrar/',
            {},
        ),
    ],
)
@pytest.mark.parametrize('token', [None, 'token-invalido'])
def test_endpoints_publicos_exigen_token_valido(
    metodo, url, payload, token, transactional_db
):
    cliente = APIClient()
    url_con_token = f'{url}?token={token}' if token else url

    if metodo == 'get':
        response = cliente.get(url_con_token)
    else:
        response = cliente.post(url_con_token, payload, format='json')

    estados_esperados = (401, 403, 404) if token else (401, 403)
    assert response.status_code in estados_esperados  # nosec B101


def test_token_lista_solo_grupos_del_periodo_activo_y_alumnos_inscritos(asistencia_context):
    cliente = asistencia_context['cliente']
    config = asistencia_context['config']
    grupo = asistencia_context['grupo']

    response_validacion = cliente.get(
        f'/api/core/asistencia-publica/publico/{config.token_acceso}/'
    )
    assert response_validacion.status_code == 200  # nosec B101

    response_grupos = cliente.get(
        '/api/academico/asistencia-publica/grupos/',
        {'token': config.token_acceso},
    )
    assert response_grupos.status_code == 200  # nosec B101
    ids_grupos = {item['id_grupo'] for item in response_grupos.data}
    assert asistencia_context['grupo_periodo_inactivo'].id_grupo not in ids_grupos  # nosec B101
    assert grupo.id_grupo in ids_grupos  # nosec B101

    response_alumnos = cliente.get(
        '/api/academico/asistencia-publica/alumnos/',
        {'token': config.token_acceso, 'grupo_id': grupo.id_grupo},
    )
    assert response_alumnos.status_code == 200  # nosec B101
    assert [item['id_alumno'] for item in response_alumnos.data] == [
        asistencia_context['alumno'].id_alumno
    ]  # nosec B101

    response_grupo_fuera_de_periodo = cliente.get(
        '/api/academico/asistencia-publica/alumnos/',
        {
            'token': config.token_acceso,
            'grupo_id': asistencia_context['grupo_periodo_inactivo'].id_grupo,
        },
    )
    assert response_grupo_fuera_de_periodo.status_code == 404  # nosec B101


def test_guardado_rechaza_alumno_ajeno_sin_escribir_ningun_registro(asistencia_context):
    cliente = asistencia_context['cliente']
    config = asistencia_context['config']
    grupo = asistencia_context['grupo']
    alumno = asistencia_context['alumno']
    alumno_ajeno = asistencia_context['alumno_otro_grupo']

    response = cliente.post(
        f'/api/academico/asistencia-publica/registrar/?token={config.token_acceso}',
        {
            'grupo_id': grupo.id_grupo,
            'asistencias': [
                {'id_alumno': alumno.id_alumno, 'estado': 'P', 'fecha': str(config.fecha_dia)},
                {'id_alumno': alumno_ajeno.id_alumno, 'estado': 'A', 'fecha': str(config.fecha_dia)},
            ],
        },
        format='json',
    )

    assert response.status_code == 400  # nosec B101
    assert Asistencias.objects.count() == 0  # nosec B101


def test_guardado_rechaza_fecha_distinta_a_la_del_enlace(asistencia_context):
    cliente = asistencia_context['cliente']
    config = asistencia_context['config']
    alumno = asistencia_context['alumno']

    response = cliente.post(
        f'/api/academico/asistencia-publica/registrar/?token={config.token_acceso}',
        {
            'grupo_id': asistencia_context['grupo'].id_grupo,
            'asistencias': [
                {'id_alumno': alumno.id_alumno, 'estado': 'P', 'fecha': '2026-11-03'},
            ],
        },
        format='json',
    )

    assert response.status_code == 400  # nosec B101
    assert Asistencias.objects.count() == 0  # nosec B101


def test_guardado_rechaza_grupo_fuera_del_periodo_del_enlace(asistencia_context):
    cliente = asistencia_context['cliente']
    config = asistencia_context['config']
    alumno = asistencia_context['alumno']

    response = cliente.post(
        f'/api/academico/asistencia-publica/registrar/?token={config.token_acceso}',
        {
            'grupo_id': asistencia_context['grupo_periodo_inactivo'].id_grupo,
            'asistencias': [
                {'id_alumno': alumno.id_alumno, 'estado': 'P', 'fecha': str(config.fecha_dia)},
            ],
        },
        format='json',
    )

    assert response.status_code == 404  # nosec B101
    assert Asistencias.objects.count() == 0  # nosec B101


def test_guardado_valido_actualiza_asistencia_del_grupo(asistencia_context):
    cliente = asistencia_context['cliente']
    config = asistencia_context['config']
    alumno = asistencia_context['alumno']

    response = cliente.post(
        f'/api/academico/asistencia-publica/registrar/?token={config.token_acceso}',
        {
            'grupo_id': asistencia_context['grupo'].id_grupo,
            'asistencias': [
                {'id_alumno': alumno.id_alumno, 'estado': 'P', 'fecha': str(config.fecha_dia)},
            ],
        },
        format='json',
    )

    assert response.status_code == 200  # nosec B101
    assert response.data['creados'] == 1  # nosec B101
    assert Asistencias.objects.get().grupo_id == asistencia_context['grupo'].id_grupo  # nosec B101


def test_guardado_rechaza_lotes_mayores_a_cien_alumnos(asistencia_context):
    config = asistencia_context['config']
    response = asistencia_context['cliente'].post(
        f'/api/academico/asistencia-publica/registrar/?token={config.token_acceso}',
        {
            'grupo_id': asistencia_context['grupo'].id_grupo,
            'asistencias': [
                {
                    'id_alumno': asistencia_context['alumno'].id_alumno,
                    'estado': 'P',
                    'fecha': str(config.fecha_dia),
                }
                for _ in range(101)
            ],
        },
        format='json',
    )

    assert response.status_code == 400  # nosec B101
    assert 'máximo de 100' in response.data['detail']  # nosec B101
    assert Asistencias.objects.count() == 0  # nosec B101


def test_enlace_expirado_no_autentica_peticion(asistencia_context, monkeypatch):
    config = asistencia_context['config']
    despues_de_vigencia = config.fecha_vigencia_fin + timedelta(seconds=1)
    monkeypatch.setattr(
        'apps.core.authentication.timezone.now',
        lambda: despues_de_vigencia,
    )

    response = asistencia_context['cliente'].get(
        '/api/academico/asistencia-publica/grupos/',
        {'token': config.token_acceso},
    )
    response_validacion = asistencia_context['cliente'].get(
        f'/api/core/asistencia-publica/publico/{config.token_acceso}/'
    )

    assert response.status_code in (401, 403)  # nosec B101
    assert response_validacion.status_code == 404  # nosec B101


def test_enlace_inactivo_no_autentica_peticion(asistencia_context):
    config = asistencia_context['config']
    config.activo = False
    config.save()

    response = asistencia_context['cliente'].get(
        '/api/academico/asistencia-publica/grupos/',
        {'token': config.token_acceso},
    )

    assert response.status_code in (401, 403, 404)  # nosec B101


@pytest.mark.parametrize('rol', ['anonimo', 'profesor'])
@pytest.mark.parametrize('url', ENDPOINTS_PII_PROTEGIDOS)
def test_exportaciones_pii_requieren_rol_administrador(url, rol):
    cliente = APIClient()
    if rol == 'profesor':
        cliente.force_authenticate(
            user=SimpleNamespace(
                username='profesor',
                rol='profesor',
                is_authenticated=True,
            )
        )

    response = cliente.get(url)

    estados_esperados = (403,) if rol == 'profesor' else (401, 403)
    assert response.status_code in estados_esperados  # nosec B101
