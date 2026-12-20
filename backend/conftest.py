"""Fixtures globales para el suite de pruebas de Django."""

import pytest
from django.apps import apps


@pytest.fixture(autouse=True)
def asegurar_institucion_predeterminada(db):
    """
    Crea la Institución #1 si no existe, para evitar errores de llave foránea
    en pruebas que crean registros en tablas managed=True con default=1
    sin especificar explícitamente la institución.
    """
    Institucion = apps.get_model('core', 'Institucion')
    if not Institucion.objects.filter(pk=1).exists():
        Institucion.objects.create(pk=1, nombre='Institución Predeterminada')