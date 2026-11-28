from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection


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

            # Asegurar existencia de la tabla buzon_soporte en MariaDB (Layerbase)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS buzon_soporte (
                    id_buzon INT AUTO_INCREMENT PRIMARY KEY,
                    tipo VARCHAR(20) NOT NULL DEFAULT 'SUGERENCIA',
                    asunto VARCHAR(200) NOT NULL,
                    descripcion TEXT NOT NULL,
                    url_origen VARCHAR(500) NULL,
                    traza_error TEXT NULL,
                    id_usuario INT NULL,
                    estado VARCHAR(20) NOT NULL DEFAULT 'PENDIENTE',
                    respuesta_admin TEXT NULL,
                    fecha_creacion DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_buzon_estado (estado),
                    INDEX idx_buzon_tipo (tipo),
                    INDEX idx_buzon_fecha (fecha_creacion)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
            """)

        self.stdout.write(self.style.SUCCESS('Esquema legacy y tabla buzon_soporte verificados.'))
