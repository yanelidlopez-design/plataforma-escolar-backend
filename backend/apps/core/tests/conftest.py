"""Fixtures para tests de core.

Re-exporta tablas_legacy desde academico para que los tests de core puedan
usar las tablas legacy (managed=False) en SQLite.
"""

import pytest


@pytest.fixture
def tablas_legacy(tablas_legacy_from_academico):
    """Re-exporta tablas_legacy desde academico/tests/conftest.py."""
    return tablas_legacy_from_academico


@pytest.fixture
def tablas_legacy_from_academico(transactional_db):
    """Crea las tablas legacy (managed=False) en la BD de test."""
    from django.db import connection

    from apps.academico.models import Alumnos, GruposAcademicos, Inscripciones
    from apps.core.models import (
        Direcciones, GradosAcademicos, NivelesEducativos,
        PeriodosAcademicos, Secciones, Turnos, Usuarios,
    )
    from apps.personal.models import (
        AlumnoRepresentante, HijosPersonal, Profesores,
        RepresentantesLegales,
    )

    MODELOS_LEGACY = [
        Usuarios,
        Direcciones,
        PeriodosAcademicos,
        NivelesEducativos,
        Turnos,
        Secciones,
        GradosAcademicos,
        Profesores,
        HijosPersonal,
        RepresentantesLegales,
        Alumnos,
        AlumnoRepresentante,
        GruposAcademicos,
        Inscripciones,
    ]

    existentes = connection.introspection.table_names()
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_keys = OFF')
    try:
        with connection.schema_editor() as schema_editor:
            for modelo in MODELOS_LEGACY:
                if modelo._meta.db_table not in existentes:
                    schema_editor.create_model(modelo)

        # Agregar columna id_institucion a tablas legacy que la necesitan
        tablas_con_institucion = [
            'usuarios', 'periodos_academicos', 'grados_academicos',
            'profesores', 'alumnos', 'grupos_academicos',
        ]
        with connection.cursor() as cursor2:
            for tabla in tablas_con_institucion:
                columnas = [col[1] for col in cursor2.execute(
                    'PRAGMA table_info(' + connection.ops.quote_name(tabla) + ')').fetchall()]
                if 'id_institucion' not in columnas:
                    cursor2.execute(
                        'ALTER TABLE ' + connection.ops.quote_name(tabla)
                        + ' ADD COLUMN id_institucion INTEGER')
                    cursor2.execute(
                        'UPDATE ' + connection.ops.quote_name(tabla)  # nosec B608
                        + ' SET id_institucion = 1')
    finally:
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_keys = ON')

    # Limpiar datos entre tests
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_keys = OFF')
    try:
        for modelo in reversed(MODELOS_LEGACY):
            with connection.cursor() as cursor:
                cursor.execute(
                    'DELETE FROM ' + connection.ops.quote_name(modelo._meta.db_table))  # nosec B608
    finally:
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_keys = ON')

    yield
