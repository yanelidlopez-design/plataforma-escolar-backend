from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management.base import OutputWrapper
from django.db import connection

from apps.core.management.commands.ensure_legacy_schema import Command


def test_legacy_schema_preflight_warns_when_columns_are_missing():
    command = Command()
    stderr = StringIO()
    command.stderr = OutputWrapper(stderr)
    cursor_context = patch(
        'apps.core.management.commands.ensure_legacy_schema.connection.cursor'
    )
    with (
        patch.object(connection.introspection, 'table_names', return_value=['alumnos']),
        patch.object(
            connection.introspection,
            'get_table_description',
            return_value=[SimpleNamespace(name='id_alumno')],
        ),
        cursor_context as cursor,
    ):
        cursor.return_value.__enter__.return_value = object()
        command._warn_missing_legacy_columns()

    output = stderr.getvalue()
    assert '[WARN]' in output
    assert 'alumnos' in output
    assert 'numero_documento_identidad' in output
