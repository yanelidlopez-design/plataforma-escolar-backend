import pytest
from django.core.exceptions import ImproperlyConfigured

from config.settings import _parse_allowed_hosts, _parse_http_origins


def test_allowed_hosts_accepts_explicit_and_dot_prefixed_hosts():
    assert _parse_allowed_hosts(
        'plataforma-escolar-backend-ed030.containers.snapdeploy.app,.snapdeploy.app',
        debug=False,
    ) == [
        'plataforma-escolar-backend-ed030.containers.snapdeploy.app',
        '.snapdeploy.app',
    ]


def test_allowed_hosts_rejects_wildcards_in_production():
    with pytest.raises(ImproperlyConfigured, match='no admite comodines'):
        _parse_allowed_hosts('*', debug=False)


@pytest.mark.parametrize('origin', ['example.com', '*', 'https://example.com/api'])
def test_http_origins_reject_non_origins(origin):
    with pytest.raises(ImproperlyConfigured, match='orígenes HTTP'):
        _parse_http_origins('CORS_ALLOWED_ORIGINS', origin)


def test_http_origins_normalizes_trailing_slash():
    assert _parse_http_origins(
        'CSRF_TRUSTED_ORIGINS',
        'https://plataforma-escolar-backend-ed030.containers.snapdeploy.app/',
    ) == ['https://plataforma-escolar-backend-ed030.containers.snapdeploy.app']
