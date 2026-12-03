#!/bin/sh
set -eu

python manage.py ensure_legacy_schema

# Si la tabla buzon_soporte ya existe (por ejemplo, de un despliegue previo donde
# ensure_legacy_schema la creó manualmente) pero la migración core.0003_buzonsoporte
# aún no está registrada en django_migrations, aplicarla con --fake para evitar
# el error "Table 'buzon_soporte' already exists" al ejecutar migrate --noinput.
python -c "
import django, os, subprocess
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()
from django.db import connection
if 'django_migrations' not in connection.introspection.table_names():
    print('Tabla django_migrations aún no existe. Se inicializará con migrate.')
else:
    with connection.cursor() as cursor:
        cursor.execute(\"SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = DATABASE() AND table_name = 'buzon_soporte'\")
        tabla_existe = cursor.fetchone()[0] > 0
        cursor.execute(\"SELECT COUNT(*) FROM django_migrations WHERE app = 'core' AND name = '0003_buzonsoporte'\")
        migracion_aplicada = cursor.fetchone()[0] > 0
    if tabla_existe and not migracion_aplicada:
        print('Tabla buzon_soporte existe pero migración no registrada. Aplicando --fake...')
        subprocess.check_call(['python', 'manage.py', 'migrate', 'core', '0003_buzonsoporte', '--fake'])
    else:
        print('Estado de buzon_soporte consistente. Sin acción necesaria.')
"

python manage.py migrate --noinput
python manage.py collectstatic --noinput
exec "$@"
