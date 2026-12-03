from django.core.cache import cache
from rest_framework import status
from rest_framework.test import APIClient

from apps.core.throttling import PublicFormThrottle


def test_public_form_throttle_limits_requests_per_ip(monkeypatch):
    monkeypatch.setattr(
        PublicFormThrottle,
        'THROTTLE_RATES',
        {'public_form': '1/minute'},
    )
    cache.clear()
    client = APIClient()
    url = '/api/core/calificacion-publica/publico/estudiantes/'

    first_request = client.get(url, REMOTE_ADDR='192.0.2.10')
    second_request = client.get(url, REMOTE_ADDR='192.0.2.10')
    other_ip_request = client.get(url, REMOTE_ADDR='192.0.2.11')

    assert first_request.status_code == status.HTTP_400_BAD_REQUEST
    assert second_request.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert other_ip_request.status_code == status.HTTP_400_BAD_REQUEST
