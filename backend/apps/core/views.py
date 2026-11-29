import logging
import secrets
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import send_mail
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import viewsets, permissions, status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.decorators import (
    action, api_view, authentication_classes, permission_classes, throttle_classes,
)
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView
from drf_yasg.utils import swagger_auto_schema
from .models import (
    Direcciones, ConfiguracionPlantel, PeriodosAcademicos,
    NivelesEducativos, Turnos, GradosAcademicos, Secciones, Usuarios,
    BuzonSoporte,
)
from apps.personal.models import RegistroPublicoPersonal, Profesores
from .serializers import (
    DireccionesSerializer, ConfiguracionPlantelSerializer, PeriodosAcademicosSerializer,
    NivelesEducativosSerializer, TurnosSerializer, GradosAcademicosSerializer,
    SeccionesSerializer, UsuariosSerializer, CambioContrasenaSerializer,
    SolicitarRestablecimientoSerializer, ConfirmarRestablecimientoSerializer,
    CustomTokenObtainPairSerializer,
    BuzonSoporteSerializer,
    BuzonSoporteCreateSerializer,
    BuzonSoporteUpdateSerializer,
    RegistroPublicoPersonalSerializer,
    RegistroPublicoPersonalTokenSerializer,
    RegistroPersonalCreateSerializer,
)

# Permisos globales para los conjuntos de vistas de control del plantel
from apps.academico.permissions import EsAdministrador
from apps.academico.models import ConfiguracionAsistenciaPublica
from apps.academico.serializers import ConfiguracionAsistenciaPublicaSerializer

@swagger_auto_schema(method='post', tags=['Authentication'])
@api_view(['POST'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
def custom_token_obtain(request):
    """Custom token endpoint for Usuarios model with nombre_usuario field"""
    username = request.data.get('username')
    password = request.data.get('password')

    if not username or not password:
        return Response(
            {'detail': 'Username and password are required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        user = Usuarios.objects.get(nombre_usuario=username)
        if user.check_password(password) and user.activo:
            refresh = RefreshToken.for_user(user)
            access_token = str(refresh.access_token)
            refresh_token = str(refresh)

            # Set access_token as HttpOnly cookie
            response = Response({
                # 'access' también en el body: en dev el frontend corre en otro
                # origen (p. ej. :5173) y las cookies SameSite=Lax no viajan en
                # XHR cross-origin, así que el cliente usa Authorization: Bearer.
                'access': access_token,
                'refresh': refresh_token,
                'user': {
                    'username': user.nombre_usuario,
                    'id_usuario': user.id_usuario,
                    'activo': user.activo
                }
            })

            # Use secure=True in production, secure=False in development
            secure_cookie = not settings.DEBUG
            response.set_cookie(
                'access_token',
                access_token,
                httponly=True,
                secure=secure_cookie,
                samesite='Lax',
                max_age=60 * 15  # 15 minutes (same as JWT access token lifetime)
            )

            return response
        else:
            return Response(
                {'detail': 'Invalid credentials'},
                status=status.HTTP_401_UNAUTHORIZED
            )
    except Usuarios.DoesNotExist:
        return Response(
            {'detail': 'Invalid credentials'},
            status=status.HTTP_401_UNAUTHORIZED
        )


class CustomTokenObtainPairView(TokenObtainPairView):
    """
    TokenObtainPairView basada en clase para core.Usuarios.

    Usa CustomTokenObtainPairSerializer (acepta 'username' o 'nombre_usuario',
    busca por nombre_usuario o email, verifica con check_password).
    Además setea el access_token como cookie HttpOnly, igual que el endpoint
    function-based custom_token_obtain.
    """

    serializer_class = CustomTokenObtainPairSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except AuthenticationFailed:
            return Response(
                {'detail': 'Invalid credentials'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        data = serializer.validated_data
        user = serializer.user

        response = Response({
            'access': data['access'],
            'refresh': data.get('refresh'),
            'user': {
                'username': user.nombre_usuario,
                'id_usuario': user.id_usuario,
                'activo': user.activo,
            },
        })

        secure_cookie = not settings.DEBUG
        response.set_cookie(
            'access_token',
            data['access'],
            httponly=True,
            secure=secure_cookie,
            samesite='Lax',
            max_age=60 * 15,  # 15 minutes (same as JWT access token lifetime)
        )
        return response


@swagger_auto_schema(method='post', tags=['Authentication'])
@api_view(['POST'])
def custom_token_logout(request):
    """Logout endpoint that clears the HttpOnly cookie"""
    response = Response({'detail': 'Successfully logged out'})
    response.delete_cookie('access_token')
    return response


class UsuariosPasswordResetTokenGenerator(PasswordResetTokenGenerator):
    def _make_hash_value(self, user, timestamp):
        return f'{user.pk}{user.clave_hash}{timestamp}{user.email}'


password_reset_token_generator = UsuariosPasswordResetTokenGenerator()


class PasswordResetThrottle(AnonRateThrottle):
    scope = 'password_reset'


@swagger_auto_schema(method='post', tags=['Authentication'])
@api_view(['POST'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
@throttle_classes([PasswordResetThrottle])
def solicitar_restauracion_contrasena(request):
    serializer = SolicitarRestablecimientoSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    email = serializer.validated_data['email']

    usuarios = Usuarios.objects.filter(email__iexact=email, activo=True)
    if usuarios.count() == 1:
        usuario = usuarios.get()
        uid = urlsafe_base64_encode(force_bytes(usuario.pk))
        token = password_reset_token_generator.make_token(usuario)
        query = urlencode({'uid': uid, 'token': token})
        frontend_url = settings.FRONTEND_URL.rstrip('/')
        if frontend_url:
            reset_url = f'{frontend_url}/recuperar-contrasena?{query}'
        else:
            reset_url = request.build_absolute_uri(f'/recuperar-contrasena?{query}')
        send_mail(
            'Restablece tu contraseña de Plataforma Escolar',
            (
                'Recibimos una solicitud para restablecer la contraseña de tu cuenta. '
                f'Usa este enlace dentro de una hora: {reset_url}\n\n'
                'Si no solicitaste este cambio, puedes ignorar este mensaje.'
            ),
            settings.DEFAULT_FROM_EMAIL,
            [usuario.email],
        )

    return Response(
        {
            'detail': (
                'Si el correo está asociado a una cuenta activa, recibirás '
                'instrucciones para restablecer la contraseña.'
            )
        },
        status=status.HTTP_202_ACCEPTED,
    )


@swagger_auto_schema(method='post', tags=['Authentication'])
@api_view(['POST'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
def confirmar_restauracion_contrasena(request):
    serializer = ConfirmarRestablecimientoSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    try:
        uid = force_str(urlsafe_base64_decode(serializer.validated_data['uid']))
        usuario = Usuarios.objects.get(pk=uid, activo=True)
    except (TypeError, ValueError, OverflowError, Usuarios.DoesNotExist):
        return Response(
            {'token': ['El enlace no es válido o ha expirado.']},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not password_reset_token_generator.check_token(
        usuario, serializer.validated_data['token']
    ):
        return Response(
            {'token': ['El enlace no es válido o ha expirado.']},
            status=status.HTTP_400_BAD_REQUEST,
        )

    usuario.set_password(serializer.validated_data['contrasena_nueva'])
    usuario.save(update_fields=['clave_hash'])
    return Response(
        {'detail': 'Contraseña restablecida correctamente.'},
        status=status.HTTP_200_OK,
    )


@swagger_auto_schema(tags=['Direcciones'])
class DireccionesViewSet(viewsets.ModelViewSet):
    queryset = Direcciones.objects.all()
    serializer_class = DireccionesSerializer
    permission_classes = [EsAdministrador]


@swagger_auto_schema(tags=['Configuración Plantel'])
class ConfiguracionPlantelViewSet(viewsets.ModelViewSet):
    queryset = ConfiguracionPlantel.objects.all()
    serializer_class = ConfiguracionPlantelSerializer
    permission_classes = [EsAdministrador]


@swagger_auto_schema(tags=['Periodos Académicos'])
class PeriodosAcademicosViewSet(viewsets.ModelViewSet):
    queryset = PeriodosAcademicos.objects.all()
    serializer_class = PeriodosAcademicosSerializer
    permission_classes = [EsAdministrador]


@swagger_auto_schema(tags=['Niveles Educativos'])
class NivelesEducativosViewSet(viewsets.ModelViewSet):
    queryset = NivelesEducativos.objects.all()
    serializer_class = NivelesEducativosSerializer
    permission_classes = [EsAdministrador]


@swagger_auto_schema(tags=['Turnos'])
class TurnosViewSet(viewsets.ModelViewSet):
    queryset = Turnos.objects.all()
    serializer_class = TurnosSerializer
    permission_classes = [EsAdministrador]


@swagger_auto_schema(tags=['Grados Académicos'])
class GradosAcademicosViewSet(viewsets.ModelViewSet):
    queryset = GradosAcademicos.objects.select_related('id_nivel').all()
    serializer_class = GradosAcademicosSerializer
    permission_classes = [EsAdministrador]


@swagger_auto_schema(tags=['Secciones'])
class SeccionesViewSet(viewsets.ModelViewSet):
    queryset = Secciones.objects.all()
    serializer_class = SeccionesSerializer
    permission_classes = [EsAdministrador]


@swagger_auto_schema(tags=['Usuarios'])
class UsuariosViewSet(viewsets.ModelViewSet):
    queryset = Usuarios.objects.all()
    serializer_class = UsuariosSerializer
    permission_classes = [EsAdministrador]

    @action(detail=False, methods=['get'], permission_classes=[permissions.IsAuthenticated])
    def me(self, request):
        """Return the authenticated user without exposing password data."""
        serializer = self.get_serializer(request.user)
        return Response(serializer.data)

    @action(
        detail=False,
        methods=['post'],
        url_path='cambiar-password',
        permission_classes=[permissions.IsAuthenticated],
    )
    def cambiar_password(self, request):
        serializer = CambioContrasenaSerializer(
            data=request.data,
            context={'user': request.user},
        )
        serializer.is_valid(raise_exception=True)
        usuario = request.user

        if not hasattr(usuario, 'check_password') or not hasattr(usuario, 'set_password'):
            return Response(
                {'detail': 'La cuenta autenticada no permite cambiar su contraseña aquí.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not usuario.check_password(serializer.validated_data['contrasena_actual']):
            return Response(
                {'contrasena_actual': ['La contraseña actual es incorrecta.']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if usuario.check_password(serializer.validated_data['contrasena_nueva']):
            return Response(
                {'contrasena_nueva': ['La nueva contraseña debe ser diferente a la actual.']},
                status=status.HTTP_400_BAD_REQUEST,
            )

        usuario.set_password(serializer.validated_data['contrasena_nueva'])
        usuario.save(update_fields=['clave_hash'])
        return Response({'detail': 'Contraseña actualizada correctamente.'})


logger = logging.getLogger(__name__)


@swagger_auto_schema(tags=['Configuración Asistencia Pública'])
class ConfiguracionAsistenciaPublicaViewSet(viewsets.ModelViewSet):
    """CRUD para la configuración de enlace público de asistencia.
    Automatiza la generación diaria del enlace activo de asistencia.
    """
    queryset = ConfiguracionAsistenciaPublica.objects.all()
    serializer_class = ConfiguracionAsistenciaPublicaSerializer
    permission_classes = [permissions.IsAuthenticated]

    def _asegurar_enlace_hoy(self):
        """Verifica si ya existe un enlace activo para hoy. Si no, lo crea automáticamente."""
        today = timezone.localdate()
        try:
            # Desactivar enlaces activos de fechas pasadas
            ConfiguracionAsistenciaPublica.objects.filter(fecha_dia__lt=today, activo=True).update(activo=False)

            enlace_hoy = ConfiguracionAsistenciaPublica.objects.filter(fecha_dia=today, activo=True).first()
            if not enlace_hoy:
                existente = ConfiguracionAsistenciaPublica.objects.filter(fecha_dia=today).first()
                if existente:
                    existente.activo = True
                    if not existente.token_acceso:
                        existente.token_acceso = secrets.token_urlsafe(32)
                    existente.save()
                    return existente
                else:
                    return ConfiguracionAsistenciaPublica.objects.create(
                        fecha_dia=today,
                        activo=True,
                        token_acceso=secrets.token_urlsafe(32),
                    )
            return enlace_hoy
        except Exception as exc:
            logger.warning('No se pudo auto-generar enlace de asistencia de hoy: %s', exc)
            return None

    def list(self, request, *args, **kwargs):
        """
        Al listar los enlaces de asistencia pública:
        1. Verifica si ya existe un enlace activo para hoy (timezone.localdate()).
        2. Si no existe, lo crea automáticamente con activo=True y token seguro.
        3. Devuelve el listado actualizado.
        """
        self._asegurar_enlace_hoy()
        return super().list(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        """
        Crea o regenera el enlace activo de hoy con valores por defecto
        sin exigir formato de fecha ni fallar por validaciones manuales.
        """
        today = timezone.localdate()
        token_nuevo = secrets.token_urlsafe(32)

        try:
            ConfiguracionAsistenciaPublica.objects.filter(fecha_dia__lt=today, activo=True).update(activo=False)
            config = ConfiguracionAsistenciaPublica.objects.filter(fecha_dia=today).first()
            if config:
                config.activo = True
                config.token_acceso = token_nuevo
                config.save()
                created = False
            else:
                config = ConfiguracionAsistenciaPublica.objects.create(
                    fecha_dia=today,
                    activo=True,
                    token_acceso=token_nuevo,
                )
                created = True
            serializer = self.get_serializer(config)
            return Response(serializer.data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)
        except Exception as exc:
            logger.warning('Fallo en creación automática de enlace de asistencia: %s', exc)
            return super().create(request, *args, **kwargs)

    @action(detail=False, methods=['post'], url_path='regenerar')
    def regenerar(self, request):
        """Regenera el token para hoy e invalida el anterior."""
        return self.create(request)


@swagger_auto_schema(method='get', tags=['Asistencia Pública'])
@api_view(['GET'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
def asistencia_publica_token(request, token=None):
    """Endpoint público para verificar un token de asistencia pública.
    - Busca la ConfiguracionAsistenciaPublica con ese token_acceso.
    - Si no existe o está inactiva, responde 404.
    - Retorna los datos básicos del enlace (fecha_dia, activo, token_acceso).
    """
    tok = token or request.query_params.get('token')
    if not tok:
        return Response({'detail': 'Token de asistencia requerido.'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        config = ConfiguracionAsistenciaPublica.objects.get(token_acceso=tok)
    except ConfiguracionAsistenciaPublica.DoesNotExist:
        return Response({'detail': 'Enlace de asistencia no encontrado.'}, status=status.HTTP_404_NOT_FOUND)

    if not config.activo:
        return Response({'detail': 'El formulario de asistencia se encuentra cerrado temporalmente.'}, status=status.HTTP_404_NOT_FOUND)

    nombre_institucion = 'Plataforma Escolar'
    try:
        from apps.core.models import ConfiguracionPlantel
        plantel = ConfiguracionPlantel.objects.first()
        if plantel and plantel.nombre_plantel:
            nombre_institucion = plantel.nombre_plantel
    except Exception:
        pass

    return Response({
        'id': config.pk,
        'id_config': config.pk,
        'token_acceso': config.token_acceso,
        'token': config.token_acceso,
        'fecha_dia': str(config.fecha_dia),
        'activo': config.activo,
        'nombre_institucion': nombre_institucion,
    }, status=status.HTTP_200_OK)


@swagger_auto_schema(method='get', tags=['Asistencia Pública'])
@api_view(['GET'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
def asistencia_publica_link(request):
    """Endpoint público que devuelve el enlace activo del día.
    - Busca la configuración de hoy marcada como `activo=True`.
    - Si no hay ninguna, responde 404.
    - Retorna la URL completa (frontend + token) y el token.
    """
    today = timezone.localdate()
    try:
        config = ConfiguracionAsistenciaPublica.objects.get(fecha_dia=today, activo=True)
    except ConfiguracionAsistenciaPublica.DoesNotExist:
        return Response({'detail': 'No hay enlace activo para hoy'}, status=404)

    public_url = f"{settings.FRONTEND_URL.rstrip('/')}/asistencia/{config.token_acceso}"
    return Response({
        'url': public_url,
        'token': config.token_acceso,
        'fecha_dia': config.fecha_dia,
    })


@swagger_auto_schema(method='get', tags=['Asistencia Pública'])
@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def asistencia_publica_redirect(request, token):
    """Redirige al frontend a la página de toma de asistencia pública."""
    public_url = f"{settings.FRONTEND_URL.rstrip('/')}/asistencia/{token}"
    return redirect(public_url)


# ---------------------------------------------------------------------------
# Buzón de Soporte - Vistas API
# ---------------------------------------------------------------------------

from rest_framework.generics import ListCreateAPIView, RetrieveUpdateDestroyAPIView
from rest_framework.filters import SearchFilter, OrderingFilter
from django.db import transaction
import traceback


class BuzonSoporteListCreateAPIView(ListCreateAPIView):
    """
    GET /api/core/buzon/   → Listar reportes (filtrable por tipo, estado)
    POST /api/core/buzon/  → Crear un nuevo reporte (autenticado o público)
    """
    queryset = BuzonSoporte.objects.all()
    serializer_class = BuzonSoporteSerializer
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ['asunto', 'descripcion', 'tipo', 'estado']
    ordering_fields = ['fecha_creacion', 'estado', 'tipo']
    ordering = ['-fecha_creacion']

    def get_permissions(self):
        if self.request.method == 'POST':
            return [permissions.AllowAny()]
        return [EsAdministrador()]

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return BuzonSoporteCreateSerializer
        return BuzonSoporteSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        tipo = self.request.query_params.get('tipo')
        estado = self.request.query_params.get('estado')
        if tipo:
            qs = qs.filter(tipo=tipo)
        if estado:
            qs = qs.filter(estado=estado)
        return qs

    def perform_create(self, serializer):
        user = self.request.user if self.request.user and self.request.user.is_authenticated else None
        serializer.save(usuario=user)


class BuzonSoporteDetailAPIView(RetrieveUpdateDestroyAPIView):
    """
    GET    /api/core/buzon/<pk>/   → Detalle de un reporte
    PATCH  /api/core/buzon/<pk>/   → Actualizar estado / respuesta (solo admin)
    DELETE /api/core/buzon/<pk>/   → Eliminar reporte (solo admin)
    """
    queryset = BuzonSoporte.objects.all()
    serializer_class = BuzonSoporteSerializer
    permission_classes = [EsAdministrador]

    def get_serializer_class(self):
        if self.request.method == 'PATCH':
            return BuzonSoporteUpdateSerializer
        return BuzonSoporteSerializer


# ---------------------------------------------------------------------------
# Registro Público de Personal - Vistas API
# ---------------------------------------------------------------------------

from rest_framework.viewsets import ViewSet
from rest_framework.decorators import action


class RegistroPublicoPersonalViewSet(ViewSet):
    """CRUD administrativo para enlaces de registro público de personal."""

    permission_classes = [EsAdministrador]

    def list(self, request):
        enlaces = RegistroPublicoPersonal.objects.all()
        serializer = RegistroPublicoPersonalSerializer(enlaces, many=True)
        return Response(serializer.data)

    def create(self, request):
        serializer = RegistroPublicoPersonalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        enlace = serializer.save()
        return Response(
            RegistroPublicoPersonalSerializer(enlace).data,
            status=status.HTTP_201_CREATED,
        )

    def retrieve(self, request, pk=None):
        try:
            enlace = RegistroPublicoPersonal.objects.get(pk=pk)
        except RegistroPublicoPersonal.DoesNotExist:
            return Response(
                {'detail': 'Enlace de registro de personal no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = RegistroPublicoPersonalSerializer(enlace)
        return Response(serializer.data)

    def partial_update(self, request, pk=None):
        try:
            enlace = RegistroPublicoPersonal.objects.get(pk=pk)
        except RegistroPublicoPersonal.DoesNotExist:
            return Response(
                {'detail': 'Enlace de registro de personal no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = RegistroPublicoPersonalSerializer(
            enlace, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def destroy(self, request, pk=None):
        try:
            enlace = RegistroPublicoPersonal.objects.get(pk=pk)
        except RegistroPublicoPersonal.DoesNotExist:
            return Response(
                {'detail': 'Enlace de registro de personal no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        enlace.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

@swagger_auto_schema(method='get', tags=['Registro Público de Personal'])
@api_view(['GET'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
def registro_publico_personal_token(request, token=None):
    """Endpoint público para validar un token de registro de personal."""
    tok = token or request.query_params.get('token')
    if not tok:
        return Response(
            {'detail': 'Token de acceso requerido.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        enlace = RegistroPublicoPersonal.objects.get(token_acceso=tok)
    except RegistroPublicoPersonal.DoesNotExist:
        return Response(
            {'detail': 'El enlace de registro de personal no existe.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    if not enlace.activo:
        return Response(
            {'detail': 'El formulario de registro de personal se encuentra cerrado temporalmente.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    nombre_institucion = 'Plataforma Escolar'
    municipio = None
    parroquia = None
    cdce_estadal = None
    try:
        config = ConfiguracionInstitucional.get_solo()
        if config.nombre_institucion:
            nombre_institucion = config.nombre_institucion
        municipio = config.municipio
        parroquia = config.parroquia
        cdce_estadal = config.cdce_estadal
    except Exception:
        pass
    categorias_validas = [
        'Profesor / Docente',
        'Obrero',
        'Cocinero / Madre Procesadora',
        'Administrativo',
        'Director',
        'Subdirector',
        'Coordinador',
    ]
    return Response({
        'valido': True,
        'token_acceso': enlace.token_acceso,
        'activo': enlace.activo,
        'nombre_institucion': nombre_institucion,
        'municipio': municipio,
        'parroquia': parroquia,
        'cdce_estadal': cdce_estadal,
        'categorias_validas': categorias_validas,
    }, status=status.HTTP_200_OK)


@swagger_auto_schema(method='post', tags=['Registro Público de Personal'])
@api_view(['POST'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
def registro_publico_personal_registrar(request):
    """Endpoint público para registrar personal mediante token válido."""
    serializer = RegistroPersonalCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    datos = serializer.validated_data
    cedula = datos['cedula'].strip().upper()
    primer_nombre = datos['primer_nombre'].strip().title()
    segundo_nombre = (datos.get('segundo_nombre') or '').strip().title()
    primer_apellido = datos['primer_apellido'].strip().title()
    segundo_apellido = (datos.get('segundo_apellido') or '').strip().title()
    telefono = (datos.get('telefono') or '').strip()
    correo = (datos.get('correo') or '').strip().lower()
    cargo = datos['cargo']
    categoria = (datos.get('categoria') or '').strip().title()
    if Profesores.objects.filter(cedula=cedula).exists():
        return Response(
            {
                'detail': f'Ya existe un registro de personal con la cédula {cedula}.',
                'cedula': cedula,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    token_valor = request.query_params.get('token') or request.data.get('token')
    if not token_valor:
        return Response(
            {'detail': 'Token de acceso requerido.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        enlace = RegistroPublicoPersonal.objects.get(token_acceso=token_valor)
    except RegistroPublicoPersonal.DoesNotExist:
        return Response(
            {'detail': 'El enlace de registro de personal no existe.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    if not enlace.activo:
        return Response(
            {'detail': 'El formulario de registro de personal se encuentra cerrado temporalmente.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    try:
        Profesores.objects.create(
            cedula=cedula,
            primer_nombre=primer_nombre,
            segundo_nombre=segundo_nombre or None,
            primer_apellido=primer_apellido,
            segundo_apellido=segundo_apellido or None,
            telefono=telefono or None,
            correo=correo or None,
            cargo=cargo,
            categoria=categoria or None,
        )
    except Exception as exc:
        return Response(
            {'detail': f'Error al guardar el registro: {str(exc)}'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    return Response({
        'detail': 'Registro de personal guardado correctamente.',
        'cedula': cedula,
        'nombre_completo': f'{primer_nombre} {segundo_nombre} {primer_apellido} {segundo_apellido}'.strip(),
        'cargo': cargo,
    }, status=status.HTTP_201_CREATED)


def buzon_soporte_exception_handler(exc, context):
    """
    Manejador de excepciones personalizado para DRF.
    Cuando ocurre un error 500 no controlado en producción (not DEBUG),
    guarda automáticamente un registro en BuzonSoporte con tipo='ERROR_SISTEMA',
    sin interrumpir la respuesta HTTP.
    """
    response = None
    try:
        from rest_framework.views import exception_handler as drf_exception_handler
        response = drf_exception_handler(exc, context)
    except Exception:
        pass

    # Si es un error 500 y no estamos en DEBUG, registrar en el buzón
    if response is not None and response.status_code == 500 and not settings.DEBUG:
        request = context.get('request')
        if request:
            # Evitar bucles infinitos: no registrar errores del propio endpoint del buzón
            path = request.get_full_path()
            if '/core/buzon/' in path:
                return response

            usuario = None
            try:
                if request.user and request.user.is_authenticated:
                    usuario = request.user
            except Exception:
                pass

            traza = traceback.format_exc()
            try:
                with transaction.atomic():
                    BuzonSoporte.objects.create(
                        tipo='ERROR_SISTEMA',
                        asunto=f'Error 500 en {request.method} {path}',
                        descripcion=str(exc) or 'Error interno del servidor',
                        url_origen=path,
                        traza_error=traza,
                        usuario=usuario,
                        estado='PENDIENTE',
                    )
            except Exception:
                # Si falla el guardado en el buzón, no hacer nada para no romper la respuesta
                pass

    return response
