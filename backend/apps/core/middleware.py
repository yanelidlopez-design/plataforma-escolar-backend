import json
import re

from django.contrib.auth import get_user_model
from django.http import HttpResponse, JsonResponse
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken


MENSAJE_MODO_EXHIBICION = (
    'Modo Exhibición: esta función es solo de lectura para demostración.'
)
CATALOGOS_DEMO = re.compile(
    r'^/api/core/(?:periodos|niveles|grados|secciones|turnos)(?:/\d+)?/?$'
)
RUTAS_LOGIN_LOGOUT = {
    '/api/core/token',
    '/api/token',
    '/api/core/logout',
    '/api/core/demo-login',
}
RUTA_DASHBOARD_ESTADISTICAS = '/api/academico/dashboard/estadisticas/'


class DemoModeMiddleware:
    """Bloquea escrituras y oculta datos operativos a las sesiones demo."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        usuario = self._usuario_demo(request)
        if usuario is None:
            return self.get_response(request)

        metodo = request.method.upper()
        ruta = request.path_info.rstrip('/')

        if metodo in {'POST', 'PUT', 'PATCH', 'DELETE'}:
            if ruta not in RUTAS_LOGIN_LOGOUT:
                return JsonResponse(
                    {'detail': MENSAJE_MODO_EXHIBICION},
                    status=403,
                )
            return self.get_response(request)

        if metodo in {'GET', 'HEAD'} and request.path_info.startswith('/api/'):
            if self._lectura_permitida(request.path_info):
                return self.get_response(request)
            return self._respuesta_vacia(request.path_info)

        return self.get_response(request)

    @staticmethod
    def _lectura_permitida(path):
        ruta = path.rstrip('/')
        return (
            ruta == '/api/core/usuarios/me'
            or CATALOGOS_DEMO.fullmatch(path) is not None
        )

    @staticmethod
    def _respuesta_vacia(path):
        response_headers = {'X-Demo-Mode': 'read-only'}
        ruta = path.lower()

        if any(segmento in ruta for segmento in ('export', 'descarga', 'pdf', 'excel', 'csv', 'docx')):
            return HttpResponse(status=204, headers=response_headers)

        if path.rstrip('/') == RUTA_DASHBOARD_ESTADISTICAS.rstrip('/'):
            return JsonResponse(
                {
                    'alumnos_registrados': 0,
                    'personal_registrado': 0,
                    'asistencias_hoy': 0,
                    'inscripciones_activas': 0,
                },
                headers=response_headers,
            )

        return JsonResponse(
            {'count': 0, 'results': []},
            headers=response_headers,
        )

    @classmethod
    def _usuario_demo(cls, request):
        usuario_sesion = getattr(request, 'user', None)
        if (
            usuario_sesion
            and getattr(usuario_sesion, 'is_authenticated', False)
            and getattr(usuario_sesion, 'activo', False)
            and getattr(usuario_sesion, 'rol', '').lower() == 'demo'
        ):
            return usuario_sesion

        token = cls._token_autorizacion(request)
        usuario = cls._usuario_desde_token(token, AccessToken) if token else None
        if usuario:
            return usuario

        if request.path_info.rstrip('/') == '/api/token/refresh/':
            refresh = cls._refresh_desde_cuerpo(request)
            return cls._usuario_desde_token(refresh, RefreshToken) if refresh else None
        return None

    @staticmethod
    def _token_autorizacion(request):
        encabezado = request.META.get('HTTP_AUTHORIZATION', '')
        partes = encabezado.split()
        if len(partes) == 2 and partes[0].lower() == 'bearer':
            return partes[1]
        return request.COOKIES.get('access_token')

    @staticmethod
    def _refresh_desde_cuerpo(request):
        try:
            payload = json.loads(request.body.decode('utf-8'))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        return payload.get('refresh') if isinstance(payload, dict) else None

    @staticmethod
    def _usuario_desde_token(token, token_class):
        try:
            token_validado = token_class(token)
            user_id = token_validado[api_settings.USER_ID_CLAIM]
            user_model = get_user_model()
            return user_model.objects.filter(
                **{api_settings.USER_ID_FIELD: user_id},
                activo=True,
                rol='demo',
            ).first()
        except (KeyError, TokenError, TypeError, ValueError):
            return None
