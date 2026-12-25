"""
Tests para el Registro Público de Personal (enlace público similar a
Inscripción Externa y Asistencia Pública).

Cubren:
  1. Generación de token por administrador (POST admin).
  2. Validación pública de token (válido e inexistente/inactivo).
  3. Registro exitoso de personal vía endpoint público.
  4. Rechazo de cédula duplicada.
"""

import pytest
from rest_framework.test import APIClient
from rest_framework import status

from apps.core.models import Usuarios
from apps.personal.models import Profesores, RegistroPublicoPersonal

MODELOS_LEGACY = [
    Usuarios,
    Profesores,
]


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def admin_user(tablas_legacy):
    return Usuarios.objects.create(
        nombre_usuario='admin_personal',
        clave_hash='pbkdf2_sha256$260000$test$testhash',
        email='admin_personal@test.com',
        rol='admin',
        activo=True,
    )


@pytest.mark.django_db
class TestRegistroPublicoPersonalAdmin:
    """Endpoints administrativos (requieren autenticación JWT)."""

    def test_crear_enlace_registro_personal(self, api_client, admin_user):
        """POST admin -> 201, se autogenera token_acceso."""
        api_client.force_authenticate(user=admin_user)
        response = api_client.post(
            '/api/core/registro-publico-personal/',
            {'activo': True},
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        assert data['activo'] is True
        assert data['token_acceso'] is not None

    def test_listar_enlaces_registro_personal(self, api_client, admin_user):
        """GET admin -> lista los enlaces creados."""
        RegistroPublicoPersonal.objects.create(activo=True)
        api_client.force_authenticate(user=admin_user)
        response = api_client.get('/api/core/registro-publico-personal/')
        assert response.status_code == status.HTTP_200_OK
        assert len(response.json()) >= 1

    def test_activar_desactivar_enlace(self, api_client, admin_user):
        """PATCH admin -> cambia el estado activo."""
        enlace = RegistroPublicoPersonal.objects.create(activo=True)
        api_client.force_authenticate(user=admin_user)
        response = api_client.patch(
            f'/api/core/registro-publico-personal/{enlace.id_config}/',
            {'activo': False},
            format='json',
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.json()['activo'] is False

    def test_eliminar_enlace(self, api_client, admin_user):
        """DELETE admin -> 204, el enlace desaparece."""
        enlace = RegistroPublicoPersonal.objects.create(activo=True)
        api_client.force_authenticate(user=admin_user)
        response = api_client.delete(
            f'/api/core/registro-publico-personal/{enlace.id_config}/'
        )
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not RegistroPublicoPersonal.objects.filter(
            id_config=enlace.id_config
        ).exists()


@pytest.mark.django_db
class TestRegistroPublicoPersonalPublico:
    """Endpoints públicos (sin autenticación, AllowAny)."""

    def test_validar_token_valido(self, api_client, tablas_legacy):
        """GET público con token activo -> 200, devuelve datos de institución y categorías."""
        enlace = RegistroPublicoPersonal.objects.create(activo=True)
        response = api_client.get(
            f'/api/core/registro-publico-personal/publico/{enlace.token_acceso}/'
        )
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data['valido'] is True
        assert data['activo'] is True
        assert data['token_acceso'] == enlace.token_acceso
        assert data['nombre_institucion'] == 'Institución Predeterminada'
        assert isinstance(data['categorias_validas'], list)
        assert 'Profesor / Docente' in data['categorias_validas']
        assert 'Obrero' in data['categorias_validas']
        assert {'value': 'Profesor', 'label': 'Profesor'} in data['cargo_opciones']
        assert data['estado_civil_opciones'] == ['Soltero', 'Casado', 'Divorciado', 'Viudo']

    def test_validar_token_inexistente(self, api_client, tablas_legacy):
        """GET público con token que no existe -> 404."""
        response = api_client.get(
            '/api/core/registro-publico-personal/publico/token_inexistente_12345/'
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_validar_token_inactivo(self, api_client, tablas_legacy):
        """GET público con token inactivo -> 404."""
        enlace = RegistroPublicoPersonal.objects.create(activo=False)
        response = api_client.get(
            f'/api/core/registro-publico-personal/publico/{enlace.token_acceso}/'
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_registro_personal_exitoso(self, api_client, tablas_legacy):
        """POST público con token válido -> 201, crea registro en Profesores."""
        enlace = RegistroPublicoPersonal.objects.create(activo=True)
        payload = {
            'cedula': 'V-12345678',
            'primer_nombre': 'Juan',
            'segundo_nombre': 'Carlos',
            'primer_apellido': 'Pérez',
            'segundo_apellido': 'García',
            'telefono': '0412-1234567',
            'correo': 'juan.perez@example.com',
            'cargo': 'Profesor',
            'categoria': 'Docente',
        }
        response = api_client.post(
            f'/api/core/registro-publico-personal/registrar/?token={enlace.token_acceso}',
            payload,
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        assert 'detail' in data
        assert data['cedula'] == 'V-12345678'
        assert Profesores.objects.filter(cedula='V-12345678').exists()
        profesor = Profesores.objects.get(cedula='V-12345678')
        assert profesor.primer_nombre == 'Juan'
        assert profesor.cargo == 'Profesor'

    def test_registro_personal_cedula_duplicada(self, api_client, tablas_legacy):
        """POST público con cédula ya existente -> 400."""
        enlace = RegistroPublicoPersonal.objects.create(activo=True)
        Profesores.objects.create(
            cedula='V-99999999',
            primer_nombre='Existente',
            primer_apellido='Usuario',
            cargo='Obrero',
        )
        payload = {
            'cedula': 'V-99999999',
            'primer_nombre': 'Otro',
            'primer_apellido': 'Registro',
            'cargo': 'Administrativo',
        }
        response = api_client.post(
            f'/api/core/registro-publico-personal/registrar/?token={enlace.token_acceso}',
            payload,
            format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        data = response.json()
        assert 'Ya existe' in data.get('detail', '')

    def test_registro_personal_ficha_completa_y_normalizada(self, api_client, tablas_legacy):
        """Guarda la ficha administrativa completa, incluidos datos opcionales de hijos."""
        enlace = RegistroPublicoPersonal.objects.create(activo=True)
        payload = {
            'cedula': ' v-10001000 ',
            'primer_nombre': '  mARia ',
            'segundo_nombre': ' elena ',
            'primer_apellido': ' rODRiguez ',
            'segundo_apellido': ' perez ',
            'telefono': ' 0412-1234567 ',
            'correo': ' MARIA@example.com ',
            'cargo': 'Profesor',
            'codigo_cargo': ' cod-01 ',
            'categoria': ' Docente de aula ',
            'fecha_nacimiento': '1990-02-03',
            'talla_zapato': ' 38 ',
            'talla_camisa': ' M ',
            'talla_pantalon': ' 40 ',
            'estado_civil': 'Casado',
            'numero_hijos': 1,
            'dependencia': ' Escuela ',
            'codigo_dependencia': ' dep-02 ',
            'titulo': ' Licenciada ',
            'especialidad': ' Educación Integral ',
            'fecha_ingreso_ministerio': '2015-09-01',
            'fecha_ingreso_institucion': '2017-01-15',
            'direccion': ' Urb. San José ',
            'hijos': [{
                'primer_nombre': ' aNA ',
                'segundo_nombre': ' maria ',
                'edad': 5,
            }],
        }

        response = api_client.post(
            f'/api/core/registro-publico-personal/registrar/?token={enlace.token_acceso}',
            payload,
            format='json',
        )

        assert response.status_code == status.HTTP_201_CREATED
        profesor = Profesores.objects.get(cedula='V-10001000')
        assert profesor.primer_nombre == 'Maria'
        assert profesor.segundo_nombre == 'Elena'
        assert profesor.primer_apellido == 'Rodriguez'
        assert profesor.segundo_apellido == 'Perez'
        assert profesor.telefono == '0412-1234567'
        assert profesor.correo == 'maria@example.com'
        assert profesor.codigo_cargo == 'COD-01'
        assert profesor.categoria == 'Docente de aula'
        assert profesor.fecha_nacimiento.isoformat() == '1990-02-03'
        assert profesor.talla_zapato == '38'
        assert profesor.estado_civil == 'Casado'
        assert profesor.numero_hijos == 1
        assert profesor.dependencia == 'Escuela'
        assert profesor.codigo_dependencia == 'DEP-02'
        assert profesor.titulo == 'Licenciada'
        assert profesor.especialidad == 'Educación Integral'
        assert profesor.fecha_ingreso_ministerio.isoformat() == '2015-09-01'
        assert profesor.fecha_ingreso_institucion.isoformat() == '2017-01-15'
        assert profesor.direccion == 'Urb. San José'
        assert profesor.id_usuario is not None
        hijo = profesor.hijos.get()
        assert (hijo.primer_nombre, hijo.segundo_nombre, hijo.edad) == ('Ana', 'Maria', 5)
        assert response.json()['datos']['hijos'][0]['primer_nombre'] == 'Ana'

    def test_registro_personal_campos_opcionales_vacios(self, api_client, tablas_legacy):
        """Convierte fechas, texto y conteos vacíos en NULL en la tabla legacy."""
        enlace = RegistroPublicoPersonal.objects.create(activo=True)
        payload = {
            'cedula': 'v-20002000',
            'primer_nombre': '  Luis ',
            'primer_apellido': '  Gómez ',
            'cargo': 'Obrero',
            'segundo_nombre': '',
            'segundo_apellido': '',
            'telefono': '',
            'correo': '',
            'codigo_cargo': '',
            'categoria': '',
            'fecha_nacimiento': '',
            'talla_zapato': '',
            'talla_camisa': '',
            'talla_pantalon': '',
            'estado_civil': '',
            'numero_hijos': '',
            'dependencia': '',
            'codigo_dependencia': '',
            'titulo': '',
            'especialidad': '',
            'fecha_ingreso_ministerio': '',
            'fecha_ingreso_institucion': '',
            'direccion': '',
        }

        response = api_client.post(
            f'/api/core/registro-publico-personal/registrar/?token={enlace.token_acceso}',
            payload,
            format='json',
        )

        assert response.status_code == status.HTTP_201_CREATED
        profesor = Profesores.objects.get(cedula='V-20002000')
        for campo in (
            'segundo_nombre', 'segundo_apellido', 'telefono', 'correo', 'codigo_cargo',
            'categoria', 'fecha_nacimiento', 'talla_zapato', 'talla_camisa',
            'talla_pantalon', 'estado_civil', 'numero_hijos', 'dependencia',
            'codigo_dependencia', 'titulo', 'especialidad', 'fecha_ingreso_ministerio',
            'fecha_ingreso_institucion', 'direccion',
        ):
            assert getattr(profesor, campo) is None, campo
        assert profesor.primer_nombre == 'Luis'
        assert profesor.primer_apellido == 'Gómez'

    def test_registro_personal_token_inactivo(self, api_client, tablas_legacy):
        """POST público con token inactivo -> 404."""
        enlace = RegistroPublicoPersonal.objects.create(activo=False)
        payload = {
            'cedula': 'V-55555555',
            'primer_nombre': 'Test',
            'primer_apellido': 'User',
            'cargo': 'Obrero',
        }
        response = api_client.post(
            f'/api/core/registro-publico-personal/registrar/?token={enlace.token_acceso}',
            payload,
            format='json',
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
