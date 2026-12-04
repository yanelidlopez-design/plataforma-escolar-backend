from django.db import migrations


def completar_columnas_aprendizaje(apps, schema_editor):
    AprendizajeAlcanzado = apps.get_model('academico', 'AprendizajeAlcanzado')
    tabla = AprendizajeAlcanzado._meta.db_table
    tablas = schema_editor.connection.introspection.table_names()
    if tabla not in tablas:
        return

    with schema_editor.connection.cursor() as cursor:
        columnas = {
            columna.name
            for columna in schema_editor.connection.introspection.get_table_description(
                cursor,
                tabla,
            )
        }

    for nombre in ('criterio', 'sugerencias', 'indicador', 'orden'):
        campo = AprendizajeAlcanzado._meta.get_field(nombre)
        if campo.column in columnas:
            continue

        definicion = campo.db_type(schema_editor.connection)
        if campo.null:
            definicion += ' NULL'
        else:
            valor_por_defecto = campo.get_default()
            if isinstance(valor_por_defecto, str):
                valor_sql = "'" + valor_por_defecto.replace("'", "''") + "'"
            else:
                valor_sql = str(valor_por_defecto)
            definicion += f' NOT NULL DEFAULT {valor_sql}'

        schema_editor.execute(
            f'ALTER TABLE {schema_editor.quote_name(tabla)} '
            f'ADD COLUMN {schema_editor.quote_name(campo.column)} {definicion}'
        )
        columnas.add(campo.column)

    if schema_editor.connection.vendor != 'mysql':
        return

    with schema_editor.connection.cursor() as cursor:
        restricciones = schema_editor.connection.introspection.get_constraints(
            cursor,
            tabla,
        )

    columnas_antiguas = ['id_alumno', 'id_periodo']
    columnas_nuevas = ['id_alumno', 'id_periodo', 'orden']
    tiene_unica_nueva = any(
        restriccion.get('unique')
        and restriccion.get('columns') == columnas_nuevas
        for restriccion in restricciones.values()
    )

    cambios = []
    for nombre, restriccion in restricciones.items():
        if (
            restriccion.get('unique')
            and restriccion.get('columns') == columnas_antiguas
        ):
            cambios.append(
                f'DROP INDEX {schema_editor.quote_name(nombre)}'
            )
    if not tiene_unica_nueva:
        cambios.append(
            'ADD UNIQUE KEY '
            f'{schema_editor.quote_name("uq_aprendizaje_alumno_periodo_orden")} '
            '(id_alumno, id_periodo, orden)'
        )
    if cambios:
        schema_editor.execute(
            f'ALTER TABLE {schema_editor.quote_name(tabla)} '
            + ', '.join(cambios)
        )


class Migration(migrations.Migration):
    dependencies = [
        ('academico', '0015_allow_null_fecha_expedicion'),
    ]

    operations = [
        migrations.RunPython(
            completar_columnas_aprendizaje,
            migrations.RunPython.noop,
        ),
    ]
