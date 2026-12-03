"""
Tests para el módulo de Calificación Pública Enlace.

Cubren:
  1. GET /api/core/calificacion-publica/ autenticado como admin (vacío y con registros).
  2. POST /api/core/calificacion-publica/ autenticado como admin.
  3. Rechazo sin autenticación (401).
  4. Enrutamiento correcto de /api/core/calificacion-publica/publico/estudiantes/.
"""

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from apps.core.models import CalificacionPublicaEnlace, Usuarios


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def admin_user(tablas_legacy):
    return Usuarios.objects.create(
        nombre_usuario='admin_calif_pub',
        clave_hash='pbkdf2_sha256$260000$test$testhash',
        email='admin_calif_pub@test.com',
        rol='admin',
        activo=True,
    )


@pytest.mark.django_db
class TestCalificacionPublicaEnlaceAdmin:
    """Endpoints administrativos para enlaces de calificación pública."""

    def test_listar_enlaces_vacio_retorna_200(self, api_client, admin_user):
        """GET /api/core/calificacion-publica/ autenticado (sin registros) -> 200 OK []."""
        api_client.force_authenticate(user=admin_user)
        response = api_client.get('/api/core/calificacion-publica/')
        assert response.status_code == status.HTTP_200_OK  # nosec B101
        assert response.data == []  # nosec B101

    def test_listar_enlaces_con_registros_retorna_200(self, api_client, admin_user):
        """GET /api/core/calificacion-publica/ autenticado (con registros) -> 200 OK."""
        enlace = CalificacionPublicaEnlace.objects.create(
            activo=True,
            lapso_permitido=1,
        )
        api_client.force_authenticate(user=admin_user)
        response = api_client.get('/api/core/calificacion-publica/')
        assert response.status_code == status.HTTP_200_OK  # nosec B101
        assert len(response.data) == 1  # nosec B101
        assert response.data[0]['token_acceso'] == enlace.token_acceso  # nosec B101
        assert response.data[0]['lapso_permitido'] == 1  # nosec B101
        assert response.data[0]['activo'] is True  # nosec B101

    def test_crear_enlace_calificacion_publica(self, api_client, admin_user):
        """POST /api/core/calificacion-publica/ -> 201 Created con token autogenerado."""
        api_client.force_authenticate(user=admin_user)
        response = api_client.post(
            '/api/core/calificacion-publica/',
            {'activo': True, 'lapso_permitido': 2},
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED  # nosec B101
        assert response.data['activo'] is True  # nosec B101
        assert response.data['lapso_permitido'] == 2  # nosec B101
        assert response.data['token_acceso']  # nosec B101

    def test_listar_enlaces_sin_autenticar_retorna_401(self, api_client):
        """GET /api/core/calificacion-publica/ sin JWT -> 401."""
        response = api_client.get('/api/core/calificacion-publica/')
        assert response.status_code == status.HTTP_401_UNAUTHORIZED  # nosec B101


@pytest.mark.django_db
class TestCalificacionPublicaRutas:
    """Verifica el enrutamiento de los endpoints públicos de calificación."""

    def test_ruta_publica_estudiantes_no_es_capturada_como_token(self, api_client):
        """GET /api/core/calificacion-publica/publico/estudiantes/ llega a la vista correcta."""
        response = api_client.get('/api/core/calificacion-publica/publico/estudiantes/')
        assert response.status_code == status.HTTP_400_BAD_REQUEST  # nosec B101
        assert 'Token de acceso requerido' in response.data['detail']  # nosec B101
