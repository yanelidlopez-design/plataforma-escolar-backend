"""Pruebas de Etapa 2: caché LocMemCache, bulk_create/bulk_update e idempotencia."""

from datetime import timedelta

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.academico.models import (
    Alumnos,
    Asistencias,
    ConfiguracionAsistenciaPublica,
    GruposAcademicos,
    Inscripciones,
    PeriodoInscripcion,
)
from apps.core.models import (
    GradosAcademicos,
    Institucion,
    NivelesEducativos,
    PeriodosAcademicos,
    Secciones,
    Turnos,
)


def _fecha_laborable():
    hoy = timezone.localdate()
    if hoy.weekday() == 5:
        return hoy - timedelta(days=1)
    if hoy.weekday() == 6:
        return hoy - timedelta(days=2)
    return hoy


def _hacer_vigente(config):
    ahora = timezone.now()
    ConfiguracionAsistenciaPublica.objects.filter(pk=config.pk).update(
        fecha_vigencia_inicio=ahora - timedelta(hours=1),
        fecha_vigencia_fin=ahora + timedelta(hours=1),
    )


@pytest.fixture
def tablas_concurrencia(transactional_db, tablas_legacy):
    """Asegura que Inscripciones y Asistencias existan en SQLite y las limpia al salir."""
    existentes = set(connection.introspection.table_names())
    modelos_extra = [Inscripciones, Asistencias]
    creadas = []
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_keys = OFF')
    try:
        with connection.schema_editor() as schema_editor:
            for modelo in modelos_extra:
                if modelo._meta.db_table not in existentes:
                    schema_editor.create_model(modelo)
                    creadas.append(modelo)
    finally:
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_keys = ON')

    def limpiar():
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_keys = OFF')
            for modelo in reversed(modelos_extra):
                if modelo._meta.db_table in connection.introspection.table_names():
                    cursor.execute(f'DELETE FROM "{modelo._meta.db_table}"')  # nosec B608
            cursor.execute('PRAGMA foreign_keys = ON')

    limpiar()
    yield
    limpiar()

    if creadas:
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_keys = OFF')
        try:
            with connection.schema_editor() as schema_editor:
                for modelo in reversed(creadas):
                    if modelo._meta.db_table in connection.introspection.table_names():
                        schema_editor.delete_model(modelo)
        finally:
            with connection.cursor() as cursor:
                cursor.execute('PRAGMA foreign_keys = ON')


@pytest.mark.django_db
class TestAltoTraficoConcurrencia:
    """Valida optimización masiva, caché de catálogos e idempotencia."""

    def _setup_grupo(self, num_alumnos=20):
        cache.clear()
        inst, _ = Institucion.objects.get_or_create(
            pk=1, defaults={'nombre': 'Colegio Concurrencia', 'activo': True},
        )
        hoy = _fecha_laborable()
        periodo = PeriodosAcademicos.objects.create(
            codigo_periodo='2025-2026-CONC',
            nombre_periodo='2025-2026 Concurrencia',
            fecha_inicio=hoy - timedelta(days=30),
            fecha_fin=hoy + timedelta(days=180),
            activo=True,
            institucion=inst,
        )
        nivel = NivelesEducativos.objects.create(nombre_nivel='Primaria')
        turno = Turnos.objects.create(nombre_turno='Mañana')
        seccion = Secciones.objects.create(nombre_seccion='U')
        grado = GradosAcademicos.objects.create(
            id_nivel=nivel, nombre_grado='4to Grado', orden=4, institucion=inst,
        )
        grupo = GruposAcademicos.objects.create(
            periodo=periodo,
            nivel=nivel,
            grado=grado,
            seccion=seccion,
            turno=turno,
            institucion=inst,
        )
        alumnos = []
        for idx in range(num_alumnos):
            alumno = Alumnos.objects.create(
                primer_nombre=f'Est{idx}',
                primer_apellido='Prueba',
                tipo_documento_identidad='V',
                numero_documento_identidad=f'V-95000{idx:03d}',
                fecha_nacimiento=hoy - timedelta(days=3650),
                genero='Masculino',
                fecha_inscripcion_inicial=hoy,
                estatus_general='Activo',
                institucion=inst,
            )
            Inscripciones.objects.create(
                alumno=alumno, grupo=grupo, estado_inscripcion='Activa',
            )
            alumnos.append(alumno)

        return inst, hoy, periodo, grupo, alumnos

    def test_asistencia_masiva_usa_bulk_ops_y_rechaza_ajenos(self, tablas_concurrencia):
        inst, hoy, _periodo, grupo, alumnos = self._setup_grupo(num_alumnos=20)
        config = ConfiguracionAsistenciaPublica.objects.create(
            fecha_dia=hoy, activo=True, institucion=inst,
        )
        _hacer_vigente(config)
        client = APIClient()

        # 1. Crear asistencia masiva para 20 alumnos (consultas O(1), no O(N))
        payload_crear = {
            'grupo_id': grupo.id_grupo,
            'asistencias': [
                {'id_alumno': a.id_alumno, 'fecha': str(hoy), 'estado': 'P'}
                for a in alumnos
            ],
        }
        with CaptureQueriesContext(connection) as ctx_create:
            res_create = client.post(
                f'/api/academico/asistencia-publica/registrar/?token={config.token_acceso}',
                payload_crear,
                format='json',
            )
        assert res_create.status_code == status.HTTP_200_OK
        assert res_create.data == {'creados': 20, 'actualizados': 0}
        assert len(ctx_create) <= 10

        # 2. Actualizar asistencia masiva (10 A, 10 P) en O(1) consultas
        payload_update = {
            'grupo_id': grupo.id_grupo,
            'asistencias': [
                {
                    'id_alumno': a.id_alumno,
                    'fecha': str(hoy),
                    'estado': 'A' if idx % 2 == 0 else 'P',
                }
                for idx, a in enumerate(alumnos)
            ],
        }
        with CaptureQueriesContext(connection) as ctx_update:
            res_update = client.post(
                f'/api/academico/asistencia-publica/registrar/?token={config.token_acceso}',
                payload_update,
                format='json',
            )
        assert res_update.status_code == status.HTTP_200_OK
        assert res_update.data == {'creados': 0, 'actualizados': 20}
        assert len(ctx_update) <= 10
        assert Asistencias.objects.filter(grupo=grupo, fecha=hoy, estado='A').count() == 10

        # 3. Rechazar alumno ajeno al grupo
        alumno_ajeno = Alumnos.objects.create(
            primer_nombre='Ajeno',
            primer_apellido='Externo',
            tipo_documento_identidad='V',
            numero_documento_identidad='V-99999999',
            fecha_nacimiento=hoy - timedelta(days=3650),
            genero='Femenino',
            fecha_inscripcion_inicial=hoy,
            estatus_general='Activo',
            institucion=inst,
        )
        res_bad = client.post(
            f'/api/academico/asistencia-publica/registrar/?token={config.token_acceso}',
            {
                'grupo_id': grupo.id_grupo,
                'asistencias': [
                    {'id_alumno': alumno_ajeno.id_alumno, 'fecha': str(hoy), 'estado': 'P'},
                ],
            },
            format='json',
        )
        assert res_bad.status_code == status.HTTP_400_BAD_REQUEST
        assert Asistencias.objects.filter(alumno=alumno_ajeno).count() == 0

    def test_inscripcion_externa_anti_duplicados_y_submission_token(self, tablas_concurrencia):
        inst, _hoy, _periodo, grupo, _alumnos = self._setup_grupo(num_alumnos=0)
        ahora = timezone.now()
        periodo_insc = PeriodoInscripcion.objects.create(
            nombre='Periodo Idempotencia',
            fecha_inicio=ahora - timedelta(days=1),
            fecha_fin=ahora + timedelta(days=5),
            activo_manual=True,
            institucion=inst,
        )
        client = APIClient()

        payload = {
            'primer_nombre': 'Sofía',
            'primer_apellido': 'Ramírez',
            'tipo_documento_identidad': 'V',
            'numero_documento_identidad': 'V-31000123',
            'cedula_escolar': '11631000123',
            'fecha_nacimiento': '2016-03-15',
            'genero': 'Femenino',
            'representante': {
                'nombre': 'Elena',
                'apellido': 'Ramírez',
                'cedula': 'V-16000123',
                'telefono': '04140001122',
            },
            'parentesco': 'Madre',
            'id_grupo': grupo.id_grupo,
            'submission_token': 'uuid-test-idempotency-001',
        }

        res_1 = client.post(
            f'/api/academico/inscripcion-externa/?token={periodo_insc.token_acceso}',
            payload,
            format='json',
        )
        assert res_1.status_code == status.HTTP_201_CREATED
        assert Alumnos.objects.filter(cedula_escolar='11631000123').count() == 1
        assert Inscripciones.objects.filter(grupo=grupo).count() == 1

        # Reenvío con el mismo submission_token -> rechazado inmediatamente
        res_dup_token = client.post(
            f'/api/academico/inscripcion-externa/?token={periodo_insc.token_acceso}',
            payload,
            format='json',
        )
        assert res_dup_token.status_code == status.HTTP_400_BAD_REQUEST
        assert Alumnos.objects.filter(cedula_escolar='11631000123').count() == 1
        assert Inscripciones.objects.filter(grupo=grupo).count() == 1

        # Reenvío con distinto submission_token pero misma cédula escolar -> rechazado por duplicado
        payload_nuevo_token = {**payload, 'submission_token': 'uuid-test-idempotency-002'}
        res_dup_doc = client.post(
            f'/api/academico/inscripcion-externa/?token={periodo_insc.token_acceso}',
            payload_nuevo_token,
            format='json',
        )
        assert res_dup_doc.status_code == status.HTTP_400_BAD_REQUEST
        assert Alumnos.objects.filter(cedula_escolar='11631000123').count() == 1
        assert Inscripciones.objects.filter(grupo=grupo).count() == 1

    def test_cache_catalogos_publicos_asistencia(self, tablas_concurrencia):
        inst, hoy, _periodo, _grupo, _alumnos = self._setup_grupo(num_alumnos=1)
        config = ConfiguracionAsistenciaPublica.objects.create(
            fecha_dia=hoy, activo=True, institucion=inst,
        )
        _hacer_vigente(config)
        client = APIClient()

        res_1 = client.get(
            f'/api/academico/asistencia-publica/grupos/?token={config.token_acceso}'
        )
        assert res_1.status_code == status.HTTP_200_OK
        assert len(res_1.data) == 1

        # Segunda petición debe servirse desde LocMemCache (0 consultas a grupos_academicos)
        with CaptureQueriesContext(connection) as ctx_cached:
            res_2 = client.get(
                f'/api/academico/asistencia-publica/grupos/?token={config.token_acceso}'
            )
        assert res_2.status_code == status.HTTP_200_OK
        assert not any('grupos_academicos' in q['sql'] for q in ctx_cached)
