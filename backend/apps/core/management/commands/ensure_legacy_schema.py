from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from apps.core.services.catalogo_escolar import asegurar_catalogos_base


LEGACY_REQUIRED_COLUMNS = {
    'direcciones': {'id_direccion', 'calle', 'ciudad', 'estado'},
    'usuarios': {'id_usuario', 'nombre_usuario', 'clave_hash', 'email', 'rol', 'activo'},
    'periodos_academicos': {'id_periodo', 'codigo_periodo', 'fecha_inicio', 'fecha_fin'},
    'niveles_educativos': {'id_nivel', 'nombre_nivel'},
    'turnos': {'id_turno', 'nombre_turno'},
    'secciones': {'id_seccion', 'nombre_seccion'},
    'grados_academicos': {'id_grado', 'id_nivel', 'nombre_grado', 'orden'},
    'profesores': {'id_profesor', 'id_usuario', 'cedula', 'especialidad'},
    'alumnos': {
        'id_alumno', 'primer_nombre', 'primer_apellido',
        'numero_documento_identidad', 'fecha_nacimiento', 'estatus_general',
    },
    'grupos_academicos': {
        'id_grupo', 'id_periodo', 'id_grado', 'id_seccion', 'id_turno',
    },
    'inscripciones': {'id_inscripcion', 'id_alumno', 'id_grupo', 'estado_inscripcion'},
    'calificaciones': {'id_calificacion', 'id_inscripcion', 'calificacion'},
    'asistencias': {'id_asistencia', 'fecha', 'id_alumno', 'id_grupo', 'estado'},
    'representantes_legales': {
        'id_representante', 'primer_nombre', 'primer_apellido', 'cedula', 'telefono_principal',
    },
    'alumno_representante': {'id_alumno', 'id_representante', 'parentesco'},
}

# Tablas legacy raíz que requieren la columna id_institucion para multi-tenant.
LEGACY_TABLES_NEEDING_INSTITUCION = [
    'usuarios',
    'periodos_academicos',
    'grados_academicos',
    'profesores',
    'alumnos',
    'grupos_academicos',
    'configuracion_plantel',
]


class Command(BaseCommand):
    help = 'Create missing legacy tables without altering existing tables or data.'

    def handle(self, *args, **options):
        schema_path = settings.BASE_DIR / 'docker-entrypoint-initdb.sql'
        try:
            statements = schema_path.read_text(encoding='utf-8').split(';')
        except OSError as exc:
            raise CommandError(f'No se pudo leer el esquema legacy: {schema_path}') from exc

        with connection.cursor() as cursor:
            for statement in statements:
                if statement.strip():
                    cursor.execute(statement)

        self._warn_missing_legacy_columns()
        self._agregar_columna_id_institucion_si_falta()
        self.stdout.write(self.style.SUCCESS('Esquema legacy verificado (tablas managed=False).'))
        # Etapa 1: garantizar catálogos educativos base para la institución 1
        try:
            resumen = asegurar_catalogos_base(institucion_id=1)
            self.stdout.write(
                self.style.SUCCESS(
                    f'Catálogos educativos base asegurados (institución 1): '
                    f'{len(resumen["niveles"])} niveles, '
                    f'{len(resumen["secciones"])} secciones, '
                    f'{len(resumen["grados"])} grados.'
                )
            )
        except Exception as exc:  # nosec B110 - no fallar el comando por catálogos
            self.stderr.write(f'[WARN] No se pudieron asegurar catálogos base: {exc}')

    def _warn_missing_legacy_columns(self):
        table_names = set(connection.introspection.table_names())
        with connection.cursor() as cursor:
            for table, required_columns in LEGACY_REQUIRED_COLUMNS.items():
                if table not in table_names:
                    self.stderr.write(f'[WARN] No existe la tabla legacy esperada: {table}.')
                    continue

                actual_columns = {
                    column.name
                    for column in connection.introspection.get_table_description(cursor, table)
                }
                missing_columns = required_columns - actual_columns
                if missing_columns:
                    columns = ', '.join(sorted(missing_columns))
                    self.stderr.write(
                        f'[WARN] La tabla legacy {table} no contiene columnas esperadas: {columns}.'
                    )

    def _agregar_columna_id_institucion_si_falta(self):
        """
        Rutina idempotente: verifica en information_schema.columns si la columna
        id_institucion existe en cada tabla legacy raíz. Si falta, la agrega como
        INT NULL DEFAULT 1 y rellena los registros existentes con 1.
        No destruye datos ni altera tablas que ya tengan la columna.
        """
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT table_name
                FROM information_schema.columns
                WHERE table_schema = DATABASE()
                  AND column_name = 'id_institucion'
                  AND table_name IN %s
                """,
                [tuple(LEGACY_TABLES_NEEDING_INSTITUCION)],
            )
            tablas_con_columna = {row[0] for row in cursor.fetchall()}

        tablas_sin_columna = [
            t for t in LEGACY_TABLES_NEEDING_INSTITUCION if t not in tablas_con_columna
        ]

        if not tablas_sin_columna:
            return

        with connection.cursor() as cursor:
            for tabla in tablas_sin_columna:
                self.stdout.write(
                    f'[INFO] Agregando columna id_institucion a la tabla legacy {tabla}...'
                )
                tabla_sql = connection.ops.quote_name(tabla)
                cursor.execute(
                    'ALTER TABLE ' + tabla_sql + ' ADD COLUMN `id_institucion` INT NULL DEFAULT 1'
                )
                cursor.execute(
                    'UPDATE ' + tabla_sql + ' SET `id_institucion` = 1 '  # nosec B608
                    'WHERE `id_institucion` IS NULL'
                )
                self.stdout.write(
                    self.style.SUCCESS(
                        f'[OK] Columna id_institucion agregada en {tabla}.'
                    )
                )
