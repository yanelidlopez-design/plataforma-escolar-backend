"""Pruebas de notificación por correo para BuzonSoporte.

Valida que:
1. Al crear un ticket vía POST /api/core/buzon/ se envía exactamente 1 correo.
2. Si send_mail falla, el POST sigue devolviendo 201 Created (el error de SMTP
   nunca interrumpe el guardado del ticket).
"""

from unittest.mock import patch

import time

import pytest
from django.core import mail
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient

from apps.core.models import BuzonSoporte


def _esperar_correo(timeout=5.0, intervalo=0.05):
    """Espera a que llegue al menos un correo al buzón de pruebas (envío async)."""
    transcurrido = 0.0
    while transcurrido < timeout and len(mail.outbox) == 0:
        time.sleep(intervalo)
        transcurrido += intervalo


@pytest.mark.django_db
@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    EMAIL_HOST_USER='soporte@plantel.example',
    DEFAULT_FROM_EMAIL='soporte@plantel.example',
    FRONTEND_URL='http://localhost:5173',
)
def test_crear_ticket_envia_un_correo():
    """POST /api/core/buzon/ debe crear el ticket y enviar 1 correo."""
    client = APIClient(REMOTE_ADDR='192.0.2.50')
    payload = {
        'tipo': 'AVERIA',
        'asunto': 'Falla de conexión en el aula 3',
        'descripcion': 'No hay internet desde las 8:00 a.m.',
        'url_origen': 'https://plantel.example/admin/dashboard/reportes',
    }

    response = client.post('/api/core/buzon/', payload, format='json')

    assert response.status_code == status.HTTP_201_CREATED
    _esperar_correo()
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ['soporte@plantel.example']
    assert '[G.A.A.E. Soporte - Ticket #' in mail.outbox[0].subject
    assert '(AVERIA) Falla de conexión en el aula 3' in mail.outbox[0].subject
    assert 'Falla de conexión en el aula 3' in mail.outbox[0].body
    assert 'No hay internet desde las 8:00 a.m.' in mail.outbox[0].body


@pytest.mark.django_db
@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    EMAIL_HOST_USER='',
    DEFAULT_FROM_EMAIL='',
    FRONTEND_URL='http://localhost:5173',
)
def test_crear_ticket_sin_email_host_user_no_envia_correo():
    """Sin EMAIL_HOST_USER no se intenta enviar correo y el ticket se guarda igual."""
    client = APIClient(REMOTE_ADDR='192.0.2.51')
    payload = {
        'tipo': 'SUGERENCIA',
        'asunto': 'Mejora de la interfaz',
        'descripcion': 'Sería útil agregar un modo oscuro.',
    }

    response = client.post('/api/core/buzon/', payload, format='json')

    assert response.status_code == status.HTTP_201_CREATED
    assert len(mail.outbox) == 0


@pytest.mark.django_db
@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    EMAIL_HOST_USER='soporte@plantel.example',
    DEFAULT_FROM_EMAIL='soporte@plantel.example',
    FRONTEND_URL='http://localhost:5173',
)
@patch('apps.core.services.notificaciones.send_mail')
def test_send_mail_fallo_no_interrumpe_guardado(mock_send_mail):
    """Si send_mail lanza excepción, el POST sigue devolviendo 201 Created."""
    mock_send_mail.side_effect = Exception('SMTP caído')

    client = APIClient(REMOTE_ADDR='192.0.2.52')
    payload = {
        'tipo': 'ERROR_SISTEMA',
        'asunto': 'Error 500 al guardar',
        'descripcion': 'Traceback completo...',
        'traza_error': 'Traceback (most recent call last):\n  File "app.py", line 42, in ...\nValueError: algo falló',
    }

    response = client.post('/api/core/buzon/', payload, format='json')

    assert response.status_code == status.HTTP_201_CREATED
    # El ticket se guardó a pesar del fallo de correo
    assert BuzonSoporte.objects.filter(asunto='Error 500 al guardar').exists()
    # Se intentó enviar el correo (falló, pero se intentó)
    mock_send_mail.assert_called_once()
