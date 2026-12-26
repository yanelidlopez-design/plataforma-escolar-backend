"""Pruebas unitarias para Etapa 3A: Materias, Calificaciones Numéricas 1–20 y Boleta Consolidada."""

from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.academico.models import (
    Alumnos,
    CalificacionNumerica,
    GruposAcademicos,
    Inscripciones,
    Materia,
)
from apps.academico.services.boleta_numerica import calcular_definitiva_materia
from apps.core.models import (
    GradosAcademicos,
    Institucion,
    NivelesEducativos,
    PeriodosAcademicos,
    Secciones,
    Turnos,
    Usuarios,
)
from apps.core.services.catalogo_escolar import asegurar_catalogos_base


def _crear_usuario(nombre_usuario, email, password, rol, institucion):
    usuario = Usuarios(
        nombre_usuario=nombre_usuario,
        email=email,
        clave_hash='placeholder',
        rol=rol,
        activo=True,
        institucion=institucion,
    )
    usuario.set_password(password)
    usuario.save()
    return usuario


def _autenticar(client, nombre_usuario, password):
    res = client.post(
        '/api/core/token/',
        {'nombre_usuario': nombre_usuario, 'password': password},
        format='json',
    )
    assert res.status_code == status.HTTP_200_OK
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {res.data["access"]}')


@pytest.fixture
def tablas_numericas(transactional_db, tablas_legacy):
    """Asegura que Inscripciones exista en SQLite para tests de calificaciones numéricas."""
    existentes = set(connection.introspection.table_names())
    creada = False
    if Inscripciones._meta.db_table not in existentes:
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_keys = OFF')
        try:
            with connection.schema_editor() as schema_editor:
                schema_editor.create_model(Inscripciones)
                creada = True
        finally:
            with connection.cursor() as cursor:
                cursor.execute('PRAGMA foreign_keys = ON')

    def limpiar():
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_keys = OFF')
            if Inscripciones._meta.db_table in connection.introspection.table_names():
                cursor.execute(f'DELETE FROM "{Inscripciones._meta.db_table}"')  # nosec B608
            cursor.execute('PRAGMA foreign_keys = ON')

    limpiar()
    yield
    limpiar()

    if creada:
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_keys = OFF')
        try:
            with connection.schema_editor() as schema_editor:
                if Inscripciones._meta.db_table in connection.introspection.table_names():
                    schema_editor.delete_model(Inscripciones)
        finally:
            with connection.cursor() as cursor:
                cursor.execute('PRAGMA foreign_keys = ON')


class TestRedondeoOficial:
    """Valida la función pura calcular_definitiva_materia con ROUND_HALF_UP."""

    def test_redondeo_oficial_hacia_arriba_desde_punto_5(self):
        # (10 + 10 + 9) / 3 = 9.67 -> 10 Aprobado
        r1 = calcular_definitiva_materia(10, 10, 9)
        assert r1['promedio_exacto'] == 9.67
        assert r1['definitiva_redondeada'] == 10
        assert r1['aprobado'] is True

        # (9 + 10 + 9) / 3 = 9.33 -> 9 Aplazado
        r2 = calcular_definitiva_materia(9, 10, 9)
        assert r2['promedio_exacto'] == 9.33
        assert r2['definitiva_redondeada'] == 9
        assert r2['aprobado'] is False

        # 9.50 -> 10 Aprobado
        r3 = calcular_definitiva_materia(9.5, None, None)
        assert r3['promedio_exacto'] == 9.5
        assert r3['definitiva_redondeada'] == 10
        assert r3['aprobado'] is True


@pytest.mark.django_db
class TestCalificacionesNumericasAPI:
    """Valida carga en lote, boleta consolidada y aislamiento multi-tenant."""

    def _setup_media_general(self):
        inst1, _ = Institucion.objects.get_or_create(
            pk=1, defaults={'nombre': 'Liceo Uno', 'activo': True},
        )
        inst2, _ = Institucion.objects.get_or_create(
            pk=2, defaults={'nombre': 'Liceo Dos', 'activo': True},
        )
        asegurar_catalogos_base(inst1.pk)
        asegurar_catalogos_base(inst2.pk)

        _crear_usuario('prof.l1', 'prof.l1@test.test', 'ClaveSegura-2026!', 'profesor', inst1)
        _crear_usuario('prof.l2', 'prof.l2@test.test', 'ClaveSegura-2026!', 'profesor', inst2)

        hoy = timezone.localdate()
        periodo_1 = PeriodosAcademicos.objects.create(
            codigo_periodo='2025-2026-MG1',
            nombre_periodo='2025-2026 MG1',
            fecha_inicio=hoy - timedelta(days=30),
            fecha_fin=hoy + timedelta(days=180),
            activo=True,
            institucion=inst1,
        )
        nivel_mg = NivelesEducativos.objects.get(nombre_nivel='Media General')
        grado_7mo = GradosAcademicos.objects.get(
            id_nivel=nivel_mg, nombre_grado='7mo Grado (1er Año)', institucion=inst1,
        )
        seccion_a = Secciones.objects.get(nombre_seccion='A')
        turno = Turnos.objects.create(nombre_turno='Mañana')

        grupo_1 = GruposAcademicos.objects.create(
            periodo=periodo_1,
            nivel=nivel_mg,
            grado=grado_7mo,
            seccion=seccion_a,
            turno=turno,
            institucion=inst1,
        )
        alumno_1 = Alumnos.objects.create(
            primer_nombre='Carlos',
            primer_apellido='Bolívar',
            tipo_documento_identidad='V',
            numero_documento_identidad='V-30111222',
            fecha_nacimiento=hoy - timedelta(days=4745),
            genero='Masculino',
            fecha_inscripcion_inicial=hoy,
            estatus_general='Activo',
            institucion=inst1,
        )
        Inscripciones.objects.create(alumno=alumno_1, grupo=grupo_1, estado_inscripcion='Activa')
        return inst1, inst2, grupo_1, alumno_1

    def test_guardar_lote_boleta_consolidada_y_aislamiento_multitenant(self, tablas_numericas):
        inst1, inst2, grupo_1, alumno_1 = self._setup_media_general()
        mate = Materia.objects.get(institucion=inst1, nombre='Matemática')
        castellano = Materia.objects.get(institucion=inst1, nombre='Castellano')

        client1 = APIClient()
        _autenticar(client1, 'prof.l1', 'ClaveSegura-2026!')

        # Carga por lote de Matemática en los 3 lapsos: 10, 10, 9 -> 9.67 -> 10 Aprobado
        for lapso, nota in ((1, '10.00'), (2, '10.00'), (3, '9.00')):
            res = client1.post(
                '/api/academico/calificaciones-numericas/guardar-lote/',
                {
                    'grupo_id': grupo_1.id_grupo,
                    'materia_id': mate.id_materia,
                    'lapso': lapso,
                    'notas': [{'alumno_id': alumno_1.id_alumno, 'nota': nota}],
                },
                format='json',
            )
            assert res.status_code == status.HTTP_200_OK
            assert res.data == {'creados': 1, 'actualizados': 0}

        # Actualizar lapso 1 de Castellano: 9, 10, 9 -> 9.33 -> 9 Aplazado
        for lapso, nota in ((1, '9.00'), (2, '10.00'), (3, '9.00')):
            res = client1.post(
                '/api/academico/calificaciones-numericas/guardar-lote/',
                {
                    'grupo_id': grupo_1.id_grupo,
                    'materia_id': castellano.id_materia,
                    'lapso': lapso,
                    'notas': [{'alumno_id': alumno_1.id_alumno, 'nota': nota}],
                },
                format='json',
            )
            assert res.status_code == status.HTTP_200_OK

        # Validar rechazo fuera de rango (nota > 20)
        res_bad = client1.post(
            '/api/academico/calificaciones-numericas/guardar-lote/',
            {
                'grupo_id': grupo_1.id_grupo,
                'materia_id': mate.id_materia,
                'lapso': 1,
                'notas': [{'alumno_id': alumno_1.id_alumno, 'nota': '21.00'}],
            },
            format='json',
        )
        assert res_bad.status_code == status.HTTP_400_BAD_REQUEST

        # Consultar boleta consolidada
        res_boleta = client1.get(
            f'/api/academico/calificaciones-numericas/boleta-consolidada/?alumno_id={alumno_1.id_alumno}&grupo_id={grupo_1.id_grupo}'
        )
        assert res_boleta.status_code == status.HTTP_200_OK
        materias_resp = res_boleta.data['materias']
        assert len(materias_resp) == 12
        assert materias_resp[0]['nombre'] == 'Castellano'
        assert materias_resp[0]['definitiva_redondeada'] == 9
        assert materias_resp[0]['aprobado'] is False

        fila_mate = next(m for m in materias_resp if m['nombre'] == 'Matemática')
        assert fila_mate['promedio_exacto'] == 9.67
        assert fila_mate['definitiva_redondeada'] == 10
        assert fila_mate['aprobado'] is True
        assert res_boleta.data['promedio_general'] == 9.5

        # Aislamiento Multi-Tenant: profesor de inst2 no puede ver ni consultar boleta de inst1
        client2 = APIClient()
        _autenticar(client2, 'prof.l2', 'ClaveSegura-2026!')
        res_cross = client2.get(
            f'/api/academico/calificaciones-numericas/boleta-consolidada/?alumno_id={alumno_1.id_alumno}&grupo_id={grupo_1.id_grupo}'
        )
        assert res_cross.status_code == status.HTTP_404_NOT_FOUND
        assert CalificacionNumerica.objects.filter(institucion=inst2).count() == 0

    def test_descargar_boleta_word_docx_valido(self, tablas_numericas):
        import io
        import docx as python_docx

        inst1, inst2, grupo_1, alumno_1 = self._setup_media_general()
        mate = Materia.objects.get(institucion=inst1, nombre='Matemática')
        CalificacionNumerica.objects.create(
            institucion=inst1,
            alumno=alumno_1,
            grupo=grupo_1,
            materia=mate,
            lapso=1,
            nota='16.00',
        )

        client1 = APIClient()
        _autenticar(client1, 'prof.l1', 'ClaveSegura-2026!')
        res = client1.get(
            f'/api/academico/calificaciones-numericas/descargar-boleta/?alumno_id={alumno_1.id_alumno}&grupo_id={grupo_1.id_grupo}'
        )
        assert res.status_code == status.HTTP_200_OK
        assert 'attachment;' in res['Content-Disposition']

        contenido = b''.join(res.streaming_content)
        doc = python_docx.Document(io.BytesIO(contenido))
        texto_tablas = '\n'.join(
            cell.text
            for table in doc.tables
            for row in table.rows
            for cell in row.cells
        )
        assert 'Castellano' in texto_tablas
        assert 'Matemática' in texto_tablas
        assert 'Orientación y Convivencia' in texto_tablas

        # Aislamiento: inst2 no puede descargar boleta de inst1
        client2 = APIClient()
        _autenticar(client2, 'prof.l2', 'ClaveSegura-2026!')
        res_cross = client2.get(
            f'/api/academico/calificaciones-numericas/descargar-boleta/?alumno_id={alumno_1.id_alumno}&grupo_id={grupo_1.id_grupo}'
        )
        assert res_cross.status_code == status.HTTP_404_NOT_FOUND
