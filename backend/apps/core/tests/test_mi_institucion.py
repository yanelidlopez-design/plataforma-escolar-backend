import pytest
from rest_framework import status
from rest_framework.test import APIClient

from apps.core.models import Institucion, Usuarios


def _crear_usuario(nombre_usuario, rol, institucion):
    usuario = Usuarios(
        nombre_usuario=nombre_usuario,
        email=f'{nombre_usuario}@test.test',
        clave_hash='placeholder',
        rol=rol,
        activo=True,
        institucion=institucion,
    )
    usuario.set_password('ClaveSegura-2026!')
    usuario.save()
    return usuario


def _cliente_autenticado(nombre_usuario):
    client = APIClient()
    response = client.post(
        '/api/core/token/',
        {'nombre_usuario': nombre_usuario, 'password': 'ClaveSegura-2026!'},
        format='json',
    )
    assert response.status_code == status.HTTP_200_OK
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {response.data["access"]}')
    return client


@pytest.mark.django_db
def test_mi_institucion_get_patch_aislado_y_configuracion_completa(tablas_legacy):
    inst1 = Institucion.objects.create(nombre='Colegio Uno', activo=True)
    inst2 = Institucion.objects.create(nombre='Colegio Dos', activo=True)
    _crear_usuario('admin.mi.institucion', 'ADMINISTRADOR', inst2)
    client = _cliente_autenticado('admin.mi.institucion')

    response = client.get('/api/core/mi-institucion/')
    assert response.status_code == status.HTTP_200_OK
    assert response.data['id_institucion'] == inst2.id_institucion
    assert response.data['configuracion_completa'] is False

    patch = client.patch(
        '/api/core/mi-institucion/',
        {
            'nombre': 'Colegio Dos Actualizado',
            'codigo_dea': 'DEA-002',
            'municipio': 'Miranda',
            'director_nombre': 'Directora Prueba',
        },
        format='json',
    )
    assert patch.status_code == status.HTTP_200_OK
    assert patch.data['configuracion_completa'] is True

    inst1.refresh_from_db()
    inst2.refresh_from_db()
    assert inst1.nombre == 'Colegio Uno'
    assert inst2.nombre == 'Colegio Dos Actualizado'
