# Plataforma Escolar

Monorepo de la plataforma escolar: Django sirve la API y el build estático de React/Vite desde un único servicio web.

## Estructura

```text
backend/
  apps/              # core, personal y academico, incluidas sus migraciones
  config/            # settings, urls, ASGI y WSGI
  manage.py
  requirements.txt
frontend/
  package.json
  vite.config.js
  src/
Dockerfile           # build de Vite y runtime Django
docker-compose.yml   # web + MariaDB
```

Los modelos legacy de personal, alumnos, calificaciones y asistencias y sus migraciones ya existían en el backend. Se conservan sus nombres y `managed = False` para no tomar control de tablas existentes. La migración `0010_reporte` añade una tabla Django administrada para registrar el estado y archivo de las exportaciones, con relaciones opcionales a Alumno y Personal.

## Requisitos

- Docker Engine y Docker Compose v2.
- Para ejecutar los proyectos fuera de Docker: Python 3.12, Node.js 20 y npm.

## Desarrollo con Docker

```sh
cp -n .env.example .env
docker compose up --build
```

La imagen compila Vite con Node 20, instala el backend en Python 3.12 y arranca Django en el puerto `8000`. El contenedor espera a que la base de datos esté disponible, ejecuta `ensure_legacy_schema` para crear las tablas legacy que falten sin alterar tablas existentes, ejecuta `python manage.py migrate --noinput` y luego inicia Gunicorn.

- Frontend SPA: <http://localhost:8000/>
- API: <http://localhost:8000/api/>
- Documentación API en modo debug: <http://localhost:8000/swagger/>

Los endpoints existentes están organizados bajo `/api/core/`, `/api/personal/` y `/api/academico/`.

Para detener los contenedores, usa `docker compose down`. Los datos de MariaDB permanecen en el volumen `mariadb_data`; para eliminarlos explícitamente usa `docker compose down -v`.

## Variables de entorno de producción

Para SnapDeploy con el dominio
`plataforma-escolar-backend-ed030.containers.snapdeploy.app`, configura estas
variables. Los valores entre `<...>` son datos que debes copiar de Layerbase o
generar; no son valores literales. No compartas ni subas los secretos al repositorio.

```dotenv
DEBUG=0
DJANGO_SECRET_KEY=<clave-aleatoria-larga-y-privada>
ALLOWED_HOSTS=plataforma-escolar-backend-ed030.containers.snapdeploy.app
CSRF_TRUSTED_ORIGINS=https://plataforma-escolar-backend-ed030.containers.snapdeploy.app
CORS_ALLOWED_ORIGINS=https://plataforma-escolar-backend-ed030.containers.snapdeploy.app
DB_NAME=<nombre-de-base-de-datos-de-Layerbase>
DB_USER=<usuario-de-Layerbase>
DB_PASSWORD=<contrasena-de-Layerbase>
DB_HOST=<host-publico-de-Layerbase>
DB_PORT=<puerto-publico-de-Layerbase>
DB_SSL_MODE=REQUIRED
DEMO_USER_EMAIL=<correo-para-la-cuenta-demo>
DEMO_USER_PASSWORD=<contrasena-unica-para-la-cuenta-demo>
```

Obtén `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` y `DB_PORT` de los datos de
conexión de MariaDB en Layerbase. También puedes usar `DATABASE_URL` en vez de las
cinco variables `DB_*`; no configures ambos métodos a la vez. En ese caso, usa la
URL externa de Layerbase y codifica en formato URL los caracteres especiales de la
contraseña, por ejemplo `DATABASE_URL=mariadb://<usuario>:<contrasena-codificada>@<host>:<puerto>/<base>?ssl-mode=REQUIRED`.

`ALLOWED_HOSTS` contiene nombres de host, sin esquema ni ruta; no uses `*` en
producción. Django permite el formato `.ejemplo.com` para aceptar ese dominio y
sus subdominios, pero `snapdeploy.app` es un dominio compartido: usa el hostname
exacto de tu servicio en vez de permitir todos los subdominios de SnapDeploy.
`CORS_ALLOWED_ORIGINS` y `CSRF_TRUSTED_ORIGINS` son orígenes completos con
`https://`, separados por comas si hay más de uno. No uses `*`.

`DEMO_USER_EMAIL` y `DEMO_USER_PASSWORD` son recomendables para reemplazar los
valores de demostración predeterminados; esa cuenta solo debe usarse con datos de
exhibición. `WEBHOOK_SECRET_TOKEN` solo hace falta si se habilita el webhook de
Google Forms. Las variables SMTP (`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`,
`EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`) solo son necesarias si se enviarán correos.
En producción, HTTPS y las cookies seguras ya quedan habilitados por defecto.

El entrypoint ejecuta `ensure_legacy_schema` antes de las migraciones. Ese comando
está incluido en el backend de la imagen; `KeyError: 'ensure_legacy_schema'` no lo
produce la validación de `ALLOWED_HOSTS`. Si persiste, comprueba el traceback
completo y que SnapDeploy esté ejecutando una imagen recién construida desde este
repositorio, no una etiqueta o revisión anterior.

## Deploy en Render

1. Crea un **Web Service** desde el repositorio y selecciona **Docker** como runtime.
2. Usa el `Dockerfile` ubicado en la raíz y deja el build context como la raíz del repositorio.
3. Define las variables de entorno de producción indicadas arriba. `DATABASE_URL` debe apuntar a una instancia MariaDB externa accesible desde Render; Compose no despliega el servicio `db` dentro de Render.
4. Configura el health check en `/` y asigna un disco persistente si el proyecto necesita conservar archivos en `media/`.

El arranque de Render también ejecuta `ensure_legacy_schema` antes de las migraciones. El archivo raíz `docker-entrypoint-initdb.sql` define el esquema estructural completo de las tablas legacy usadas por el backend: usuarios/direcciones, personal, alumnos, períodos/grupos, inscripciones, calificaciones, asistencias y representantes. Todas las instrucciones usan `CREATE TABLE IF NOT EXISTS`; no importan filas ni reemplazan tablas existentes.

## Publicar una imagen Docker para SnapDeploy

El workflow `.github/workflows/publish-container.yml` construye la aplicación con el
`Dockerfile` de la raíz y publica la imagen en GitHub Container Registry (GHCR) al
actualizar `master`, o cuando se ejecuta manualmente desde GitHub Actions. Publica
las etiquetas `latest` y `sha-<commit>`.

Para usarla en SnapDeploy:

1. Confirma los cambios y súbelos a `master` para iniciar el workflow. Espera a que
   **Publish container image** termine correctamente en la pestaña **Actions**.
2. En GitHub, abre el paquete `plataforma-escolar-backend` asociado al repositorio,
   entra en **Package settings** y cambia su visibilidad a **Public** si SnapDeploy
   requiere una imagen pública.
3. En SnapDeploy, selecciona **Imagen pública de Docker por nombre** e indica
   `ghcr.io/yanelidlopez-design/plataforma-escolar-backend:latest`. Configura el
   puerto del contenedor como `8000`.
4. Añade en SnapDeploy las variables de entorno de producción documentadas arriba.
   No incluyas secretos en la imagen ni en el repositorio.

La instancia gratuita de SnapDeploy puede dormir y no ofrece disco persistente.
Los archivos guardados en `media/` pueden perderse al reiniciar o volver a desplegar;
mantén los respaldos de datos en un almacenamiento separado.

## Migraciones y esquema legacy

Las migraciones existentes de `backend/apps/` se conservan y se agrega `academico.0010_reporte`. Varias entidades legacy usan `managed = False`, por lo que `migrate` no crea sus tablas. El entrypoint aplica primero el esquema SQL versionado y luego las migraciones. En una instalación con tablas preexistentes, `CREATE TABLE IF NOT EXISTS` las deja intactas, pero no verifica ni actualiza su estructura; valida previamente que coincidan con los modelos desplegados. Para copiar los registros de otro entorno, restaura un dump validado en la base destino antes de desplegar. El esquema de arranque no incluye datos de ejemplo ni credenciales de usuarios.
