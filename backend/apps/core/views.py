import logging
import secrets
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.db import DatabaseError, IntegrityError
from django.db.models import Count
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import viewsets, permissions, status
from rest_framework.generics import ListCreateAPIView, RetrieveUpdateAPIView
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
    BuzonSoporte, CalificacionPublicaEnlace, Institucion,
)
from .demo import DemoUserConfigurationError, ensure_demo_user
from apps.personal.models import RegistroPublicoPersonal, Profesores
from apps.personal.services import PersonalService
from apps.academico.models import (
    Alumnos, GruposAcademicos, Inscripciones, CriterioEvaluacion,
    CriterioPeriodo, EvaluacionLapsoCriterio, ConstanciaProsecucionFinal,
    PeriodoCalificacion, ConfiguracionInstitucional,
)
from rest_framework.viewsets import ViewSet
from django.db import transaction
import re
import threading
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
    CalificacionPublicaEnlaceSerializer,
    CalificacionGuardarInputSerializer,
    InstitucionSaaSSerializer,
    CrearInstitucionConAdminSerializer,
)

# Permisos globales para los conjuntos de vistas de control del plantel
from apps.academico.permissions import EsAdministrador
from apps.core.permissions import EsSuperAdmin
from apps.academico.models import ConfiguracionAsistenciaPublica
from apps.academico.serializers import ConfiguracionAsistenciaPublicaSerializer
from .throttling import PublicFormThrottle
from apps.core.services.notificaciones import enviar_correo_sistema
from apps.core.services.notificaciones import notificar_nuevo_ticket_buzon
from apps.core.mixins import TenantQuerysetMixin

@swagger_auto_schema(method='post', tags=['Authentication'])
@api_view(['POST'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
def custom_token_obtain(request):
    """Custom token endpoint for Usuarios model with nombre_usuario field"""
    username = request.data.get('username') or request.data.get('nombre_usuario')
    password = request.data.get('password')

    if not username or not password:
        return Response(
            {'detail': 'Username and password are required'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        user = Usuarios.objects.get(nombre_usuario=username)
    except Usuarios.DoesNotExist:
        return Response(
            {'detail': 'Invalid credentials'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    if not user.check_password(password) or not user.activo:
        return Response(
            {'detail': 'Invalid credentials'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    # Multi-tenant: validar que la institución no esté suspendida
    # (salvo que el usuario sea SUPERADMIN)
    es_superadmin = (
        user.rol == 'SUPERADMIN' or getattr(user, 'is_superuser', False)
    )
    institucion = getattr(user, 'institucion', None)
    if institucion is not None and not institucion.activo and not es_superadmin:
        return Response(
            {'detail': (
                'El acceso para esta institución educativa se encuentra '
                'suspendido. Contacte al soporte de G.A.A.E.'
            )},
            status=status.HTTP_403_FORBIDDEN,
        )

    refresh = RefreshToken.for_user(user)
    access_token = str(refresh.access_token)
    refresh_token = str(refresh)

    # Inyectar claims de institución en el token de acceso
    from rest_framework_simplejwt.tokens import AccessToken
    access = AccessToken()
    access['user_id'] = user.id_usuario
    token_institucion = getattr(user, 'institucion', None)
    access['institucion_id'] = (
        getattr(token_institucion, 'id_institucion', None) or 1
    )
    access['institucion_nombre'] = (
        getattr(token_institucion, 'nombre', None)
        or 'Gestión Académica y Administrativa Escolar'
    )
    access['es_superadmin'] = bool(es_superadmin)
    access['rol'] = user.rol
    access_token = str(access)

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
            'activo': user.activo,
            'institucion_id': access['institucion_id'],
            'institucion_nombre': access['institucion_nombre'],
            'es_superadmin': access['es_superadmin'],
            'rol': user.rol,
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

        # Multi-tenant: extraer claims del token de acceso
        access_token_str = data.get('access', '')
        try:
            from rest_framework_simplejwt.tokens import AccessToken
            decoded = AccessToken(access_token_str)
            institucion_id = decoded.get('institucion_id', 1)
            institucion_nombre = decoded.get(
                'institucion_nombre',
                'Gestión Académica y Administrativa Escolar',
            )
            es_superadmin = decoded.get('es_superadmin', False)
        except Exception:
            institucion_id = 1
            institucion_nombre = 'Gestión Académica y Administrativa Escolar'
            es_superadmin = False

        response = Response({
            'access': data['access'],
            'refresh': data.get('refresh'),
            'user': {
                'username': user.nombre_usuario,
                'id_usuario': user.id_usuario,
                'activo': user.activo,
                'institucion_id': institucion_id,
                'institucion_nombre': institucion_nombre,
                'es_superadmin': es_superadmin,
                'rol': user.rol,
            },
        })

        secure_cookie = not settings.DEBUG
        response.set_cookie(
            'access_token',
            data['access'],
            httponly=True,
            secure=secure_cookie,
            samesite='Lax',
            max_age=60 * 15,
        )
        return response


@swagger_auto_schema(method='post', tags=['Authentication'])
@api_view(['POST'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
@throttle_classes([PublicFormThrottle])
def demo_login(request):
    """Emite una sesión limitada para el modo de exhibición público."""
    try:
        usuario = ensure_demo_user()
    except DemoUserConfigurationError:
        logger.exception('No se pudo habilitar la sesión de exhibición.')
        return Response(
            {'detail': 'El modo de exhibición no está disponible temporalmente.'},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    if not usuario.activo:
        return Response(
            {'detail': 'El modo de exhibición no está disponible temporalmente.'},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    refresh = RefreshToken.for_user(usuario)
    refresh['rol'] = 'demo'
    access = str(refresh.access_token)
    response = Response({
        'access': access,
        'user': {
            'nombre_usuario': usuario.nombre_usuario,
            'id_usuario': usuario.id_usuario,
            'activo': usuario.activo,
            'rol': usuario.rol,
        },
    })
    response.set_cookie(
        'access_token',
        access,
        httponly=True,
        secure=not settings.DEBUG,
        samesite='Lax',
        max_age=60 * 15,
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
        send_mail_task = lambda: enviar_correo_sistema(
            usuario.email,
            'Restablece tu contraseña de Plataforma Escolar',
            (
                'Recibimos una solicitud para restablecer la contraseña de tu cuenta. '
                f'Usa este enlace dentro de una hora: {reset_url}\n\n'
                'Si no solicitaste este cambio, puedes ignorar este mensaje.'
            ),
        )
        threading.Thread(target=send_mail_task, daemon=True).start()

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
    pagination_class = None


@swagger_auto_schema(tags=['Configuración Plantel'])
class ConfiguracionPlantelViewSet(viewsets.ModelViewSet):
    queryset = ConfiguracionPlantel.objects.all()
    serializer_class = ConfiguracionPlantelSerializer
    permission_classes = [EsAdministrador]
    pagination_class = None


@swagger_auto_schema(tags=['Periodos Académicos'])
class PeriodosAcademicosViewSet(TenantQuerysetMixin, viewsets.ModelViewSet):
    queryset = PeriodosAcademicos.objects.all()
    serializer_class = PeriodosAcademicosSerializer
    permission_classes = [EsAdministrador]
    pagination_class = None
    tenant_lookup_field = 'institucion_id'


@swagger_auto_schema(tags=['Niveles Educativos'])
class NivelesEducativosViewSet(viewsets.ModelViewSet):
    queryset = NivelesEducativos.objects.all()
    serializer_class = NivelesEducativosSerializer
    permission_classes = [EsAdministrador]
    pagination_class = None


@swagger_auto_schema(tags=['Turnos'])
class TurnosViewSet(viewsets.ModelViewSet):
    queryset = Turnos.objects.all()
    serializer_class = TurnosSerializer
    permission_classes = [EsAdministrador]
    pagination_class = None


@swagger_auto_schema(tags=['Grados Académicos'])
class GradosAcademicosViewSet(TenantQuerysetMixin, viewsets.ModelViewSet):
    queryset = GradosAcademicos.objects.select_related('id_nivel').all()
    serializer_class = GradosAcademicosSerializer
    permission_classes = [EsAdministrador]
    pagination_class = None
    tenant_lookup_field = 'institucion_id'


@swagger_auto_schema(tags=['Secciones'])
class SeccionesViewSet(viewsets.ModelViewSet):
    queryset = Secciones.objects.all()
    serializer_class = SeccionesSerializer
    permission_classes = [EsAdministrador]
    pagination_class = None


@swagger_auto_schema(tags=['Usuarios'])
class UsuariosViewSet(TenantQuerysetMixin, viewsets.ModelViewSet):
    queryset = Usuarios.objects.all()
    serializer_class = UsuariosSerializer
    permission_classes = [EsAdministrador]
    tenant_lookup_field = 'institucion_id'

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
    permission_classes = [EsAdministrador]
    pagination_class = None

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
@throttle_classes([PublicFormThrottle])
def asistencia_publica_token(request, token=None):
    """Endpoint público para verificar un token de asistencia pública.
    - Busca la ConfiguracionAsistenciaPublica con ese token_acceso.
    - Si no existe, está inactiva o fuera de vigencia, responde 404.
    - Retorna los datos básicos del enlace (fecha_dia, activo, token_acceso).
    """
    tok = token or request.query_params.get('token')
    if not tok:
        return Response({'detail': 'Token de asistencia requerido.'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        config = ConfiguracionAsistenciaPublica.objects.get(token_acceso=tok)
    except ConfiguracionAsistenciaPublica.DoesNotExist:
        return Response({'detail': 'Enlace de asistencia no encontrado.'}, status=status.HTTP_404_NOT_FOUND)

    if not config.esta_vigente():
        return Response(
            {'detail': 'El formulario de asistencia se encuentra cerrado o fuera de vigencia.'},
            status=status.HTTP_404_NOT_FOUND,
        )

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
@permission_classes([permissions.IsAuthenticated, EsAdministrador])
def asistencia_publica_link(request):
    """Endpoint administrativo que devuelve el enlace activo del día.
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
@authentication_classes([])
@permission_classes([permissions.AllowAny])
@throttle_classes([PublicFormThrottle])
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


class BuzonSoporteListCreateAPIView(TenantQuerysetMixin, ListCreateAPIView):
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
    pagination_class = None
    tenant_lookup_field = 'institucion_id'

    def get_throttles(self):
        if self.request.method == 'POST':
            return [PublicFormThrottle()]
        return []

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
        ticket = serializer.save(usuario=user)
        notificar_nuevo_ticket_buzon(ticket)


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
@throttle_classes([PublicFormThrottle])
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
    cargo_opciones = [
        {'value': value, 'label': label}
        for value, label in Profesores.CARGO_CHOICES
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
        'cargo_opciones': cargo_opciones,
        'estado_civil_opciones': [
            value for value, _label in Profesores.ESTADO_CIVIL_CHOICES
        ],
    }, status=status.HTTP_200_OK)


@swagger_auto_schema(method='post', tags=['Registro Público de Personal'])
@api_view(['POST'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
@throttle_classes([PublicFormThrottle])
def registro_publico_personal_registrar(request):
    """Endpoint público para registrar personal mediante token válido."""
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

    serializer = RegistroPersonalCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    datos = dict(serializer.validated_data)
    datos['cedula'] = datos['cedula'].strip().upper()
    for campo in ('primer_nombre', 'segundo_nombre', 'primer_apellido', 'segundo_apellido'):
        valor = (datos.get(campo) or '').strip()
        datos[campo] = valor.title() if valor else None
    for campo in (
        'telefono', 'categoria', 'talla_zapato', 'talla_camisa', 'talla_pantalon',
        'dependencia', 'titulo', 'especialidad', 'direccion',
    ):
        valor = (datos.get(campo) or '').strip()
        datos[campo] = valor or None
    for campo in ('codigo_cargo', 'codigo_dependencia'):
        valor = (datos.get(campo) or '').strip()
        datos[campo] = valor.upper() if valor else None
    correo = (datos.get('correo') or '').strip().lower()
    datos['correo'] = correo or None
    for campo in ('fecha_nacimiento', 'fecha_ingreso_ministerio', 'fecha_ingreso_institucion', 'numero_hijos'):
        datos.setdefault(campo, None)
    estado_civil = (datos.get('estado_civil') or '').strip()
    datos['estado_civil'] = estado_civil or None

    hijos = datos.pop('hijos', [])
    for hijo in hijos:
        hijo['primer_nombre'] = hijo['primer_nombre'].strip().title()
        segundo_nombre = (hijo.get('segundo_nombre') or '').strip()
        hijo['segundo_nombre'] = segundo_nombre.title() if segundo_nombre else None
    datos['hijos'] = hijos

    cedula = datos['cedula']
    if Profesores.objects.filter(cedula=cedula).exists():
        return Response(
            {
                'detail': f'Ya existe un registro de personal con la cédula {cedula}.',
                'cedula': cedula,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        personal = PersonalService.crear_personal_con_usuario(datos, correo)
    except IntegrityError:
        if Profesores.objects.filter(cedula=cedula).exists():
            return Response(
                {
                    'detail': f'Ya existe un registro de personal con la cédula {cedula}.',
                    'cedula': cedula,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        logger.exception('Error de integridad al registrar personal vía enlace público.')
        return Response(
            {'detail': 'No se pudo guardar el registro de personal. Intente nuevamente.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    except DatabaseError:
        logger.exception('Error de base de datos al registrar personal vía enlace público.')
        return Response(
            {'detail': 'No se pudo guardar el registro de personal. Intente nuevamente.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    campos_confirmacion = (
        'cedula', 'primer_nombre', 'segundo_nombre', 'primer_apellido', 'segundo_apellido',
        'telefono', 'correo', 'cargo', 'codigo_cargo', 'categoria', 'fecha_nacimiento',
        'talla_zapato', 'talla_camisa', 'talla_pantalon', 'estado_civil', 'numero_hijos',
        'dependencia', 'codigo_dependencia', 'titulo', 'especialidad',
        'fecha_ingreso_ministerio', 'fecha_ingreso_institucion', 'direccion',
    )
    datos_confirmacion = {
        campo: getattr(personal, campo)
        for campo in campos_confirmacion
    }
    datos_confirmacion['edad'] = personal.edad
    datos_confirmacion['tiempo_servicio'] = personal.tiempo_servicio
    datos_confirmacion['hijos'] = list(
        personal.hijos.values('primer_nombre', 'segundo_nombre', 'edad')
    )
    nombre_completo = ' '.join(
        valor for valor in (
            personal.primer_nombre,
            personal.segundo_nombre,
            personal.primer_apellido,
            personal.segundo_apellido,
        ) if valor
    )
    return Response({
        'detail': 'Registro de personal guardado correctamente.',
        'cedula': personal.cedula,
        'nombre_completo': nombre_completo,
        'cargo': personal.cargo,
        'datos': datos_confirmacion,
    }, status=status.HTTP_201_CREATED)


class CalificacionPublicaEnlaceViewSet(ViewSet):
    """CRUD administrativo para enlaces de calificación pública."""

    permission_classes = [EsAdministrador]

    def list(self, request):
        enlaces = CalificacionPublicaEnlace.objects.all()
        serializer = CalificacionPublicaEnlaceSerializer(enlaces, many=True)
        return Response(serializer.data)

    def create(self, request):
        serializer = CalificacionPublicaEnlaceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        enlace = serializer.save()
        return Response(
            CalificacionPublicaEnlaceSerializer(enlace).data,
            status=status.HTTP_201_CREATED,
        )

    def retrieve(self, request, pk=None):
        try:
            enlace = CalificacionPublicaEnlace.objects.get(pk=pk)
        except CalificacionPublicaEnlace.DoesNotExist:
            return Response(
                {'detail': 'Enlace de calificación pública no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = CalificacionPublicaEnlaceSerializer(enlace)
        return Response(serializer.data)

    def partial_update(self, request, pk=None):
        try:
            enlace = CalificacionPublicaEnlace.objects.get(pk=pk)
        except CalificacionPublicaEnlace.DoesNotExist:
            return Response(
                {'detail': 'Enlace de calificación pública no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = CalificacionPublicaEnlaceSerializer(
            enlace, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def destroy(self, request, pk=None):
        try:
            enlace = CalificacionPublicaEnlace.objects.get(pk=pk)
        except CalificacionPublicaEnlace.DoesNotExist:
            return Response(
                {'detail': 'Enlace de calificación pública no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        enlace.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _grupo_es_inicial_o_preescolar(grupo):
    nombres_nivel = [
        grupo.nivel.nombre_nivel if grupo.nivel_id else '',
        grupo.grado.nombre_grado if grupo.grado_id else '',
    ]
    if grupo.grado_id and grupo.grado.id_nivel_id:
        nombres_nivel.append(grupo.grado.id_nivel.nombre_nivel)
    return any(
        'inicial' in nombre.casefold() or 'preescolar' in nombre.casefold()
        for nombre in nombres_nivel
    )


def _validar_ambito_calificacion_publica(enlace, grupo=None, lapso=None):
    if not enlace.activo:
        return None, Response(
            {'detail': 'El formulario de calificación pública se encuentra cerrado temporalmente.'},
            status=status.HTTP_404_NOT_FOUND,
        )

    if grupo is not None:
        if not grupo.periodo.activo:
            return None, Response(
                {'detail': 'No existe un grupo activo para el grado y sección seleccionados.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        if _grupo_es_inicial_o_preescolar(grupo):
            return None, Response(
                {'detail': 'Educación Inicial/Preescolar no lleva calificación cualitativa de Primaria.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

    if lapso is None:
        lapso = enlace.lapso_permitido
    if lapso is None:
        periodos = [
            periodo for periodo in PeriodoCalificacion.objects.all()
            if periodo.esta_abierto()
        ]
        if not periodos:
            return None, Response(
                {'detail': 'No hay períodos de calificación abiertos para este enlace.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        return periodos, None

    try:
        lapso = int(lapso)
    except (TypeError, ValueError):
        return None, Response(
            {'detail': 'El lapso debe ser un número entero (1, 2 o 3).'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if lapso not in (1, 2, 3):
        return None, Response(
            {'detail': 'El lapso debe estar entre 1 y 3.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if enlace.lapso_permitido and lapso != enlace.lapso_permitido:
        return None, Response(
            {
                'detail': f'Este enlace solo permite gestionar calificaciones del lapso {enlace.lapso_permitido}.',
                'lapso_permitido': enlace.lapso_permitido,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        periodo = PeriodoCalificacion.objects.get(numero_periodo=lapso)
    except PeriodoCalificacion.DoesNotExist:
        return None, Response(
            {'detail': f'No existe un período de calificación configurado para el lapso {lapso}.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    if not periodo.esta_abierto():
        return None, Response(
            {'detail': f'El período de calificación del lapso {lapso} está cerrado.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return [periodo], None


@swagger_auto_schema(method='get', tags=['Calificación Pública'])
@api_view(['GET'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
@throttle_classes([PublicFormThrottle])
def calificacion_publica_token(request, token=None):
    """Endpoint público para validar un token de calificación pública."""
    tok = token or request.query_params.get('token')
    if not tok:
        return Response(
            {'detail': 'Token de acceso requerido.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        enlace = CalificacionPublicaEnlace.objects.get(token_acceso=tok)
    except CalificacionPublicaEnlace.DoesNotExist:
        return Response(
            {'detail': 'El enlace de calificación pública no existe.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    if not enlace.activo:
        return Response(
            {'detail': 'El formulario de calificación pública se encuentra cerrado temporalmente.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    periodos_abiertos, error = _validar_ambito_calificacion_publica(enlace)
    if error is not None:
        return error
    periodos_abiertos_ids = [periodo.id for periodo in periodos_abiertos]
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
    periodo_escolar = None
    try:
        periodo_activo = (
            PeriodosAcademicos.objects
            .filter(activo=True)
            .order_by('-fecha_inicio')
            .first()
        )
        if periodo_activo:
            coincidencia = re.search(
                r'(\d{4}-\d{4})',
                f'{periodo_activo.nombre_periodo} {periodo_activo.codigo_periodo}',
            )
            if coincidencia:
                periodo_escolar = coincidencia.group(1)
    except Exception:
        pass
    grados_disponibles = []
    grupos_permitidos_ids = set()
    try:
        grupos = (
            GruposAcademicos.objects
            .select_related('grado__id_nivel', 'seccion', 'nivel', 'turno', 'periodo')
            .filter(periodo__activo=True)
            .distinct()
            .order_by('grado__nombre_grado', 'seccion__nombre_seccion')
        )
        grados_vistos = set()
        for grupo in grupos:
            if _grupo_es_inicial_o_preescolar(grupo):
                continue
            grupos_permitidos_ids.add(grupo.id_grupo)
            nivel = grupo.nivel or grupo.grado.id_nivel
            nivel_nombre = nivel.nombre_nivel if nivel else ''
            key = f"{grupo.grado_id}-{grupo.seccion_id}"
            if key not in grados_vistos:
                grados_vistos.add(key)
                grados_disponibles.append({
                    'id_grado': grupo.grado_id,
                    'nombre_grado': grupo.grado.nombre_grado,
                    'id_seccion': grupo.seccion_id,
                    'nombre_seccion': grupo.seccion.nombre_seccion,
                    'nombre_nivel': nivel_nombre,
                    'nombre_turno': grupo.turno.nombre_turno if grupo.turno else None,
                })
    except Exception:
        pass
    criterios_por_grado = []
    try:
        criterios_qs = (
            CriterioEvaluacion.objects
            .select_related('grupo__grado', 'grupo__seccion')
            .filter(
                grupo_id__in=grupos_permitidos_ids,
                periodos_configurados__periodo_id__in=periodos_abiertos_ids,
            )
            .distinct()
            .order_by('grupo__grado__nombre_grado', 'grupo__seccion__nombre_seccion', 'materia_nombre')
        )
        criterios_agrupados = {}
        for criterio in criterios_qs:
            key = f"{criterio.grupo.grado_id}-{criterio.grupo.seccion_id}"
            if key not in criterios_agrupados:
                criterios_agrupados[key] = {
                    'id_grado': criterio.grupo.grado_id,
                    'nombre_grado': criterio.grupo.grado.nombre_grado,
                    'id_seccion': criterio.grupo.seccion_id,
                    'nombre_seccion': criterio.grupo.seccion.nombre_seccion,
                    'criterios': [],
                }
            criterios_agrupados[key]['criterios'].append({
                'id': criterio.id,
                'materia_nombre': criterio.materia_nombre,
                'descripcion_criterio': criterio.descripcion_criterio,
            })
        criterios_por_grado = list(criterios_agrupados.values())
    except Exception:
        pass
    indicadores_validos = ['PL', 'L', 'PM', 'EP', 'I']
    return Response({
        'valido': True,
        'token_acceso': enlace.token_acceso,
        'activo': enlace.activo,
        'lapso_permitido': enlace.lapso_permitido,
        'nombre_institucion': nombre_institucion,
        'municipio': municipio,
        'parroquia': parroquia,
        'cdce_estadal': cdce_estadal,
        'periodo_escolar': periodo_escolar,
        'grados_disponibles': grados_disponibles,
        'criterios_por_grado': criterios_por_grado,
        'indicadores_validos': indicadores_validos,
    }, status=status.HTTP_200_OK)


@swagger_auto_schema(method='get', tags=['Calificación Pública'])
@api_view(['GET'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
@throttle_classes([PublicFormThrottle])
def calificacion_publica_estudiantes(request):
    """Endpoint público para obtener la nómina de estudiantes de un grado/sección."""
    token_valor = request.query_params.get('token')
    grado_id = request.query_params.get('grado')
    seccion_id = request.query_params.get('seccion')
    lapso = request.query_params.get('lapso')
    if not token_valor:
        return Response(
            {'detail': 'Token de acceso requerido.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not grado_id or not seccion_id:
        return Response(
            {'detail': 'Debe indicar grado y sección.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        enlace = CalificacionPublicaEnlace.objects.get(token_acceso=token_valor)
    except CalificacionPublicaEnlace.DoesNotExist:
        return Response(
            {'detail': 'El enlace de calificación pública no existe.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    if not enlace.activo:
        return Response(
            {'detail': 'El formulario de calificación pública se encuentra cerrado temporalmente.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    periodo_escolar = None
    try:
        periodo_activo = (
            PeriodosAcademicos.objects
            .filter(activo=True)
            .order_by('-fecha_inicio')
            .first()
        )
        if periodo_activo:
            coincidencia = re.search(
                r'(\d{4}-\d{4})',
                f'{periodo_activo.nombre_periodo} {periodo_activo.codigo_periodo}',
            )
            if coincidencia:
                periodo_escolar = coincidencia.group(1)
    except Exception:
        pass
    grupo = (
        GruposAcademicos.objects
        .select_related('grado__id_nivel', 'seccion', 'nivel', 'periodo')
        .filter(
            grado_id=grado_id,
            seccion_id=seccion_id,
            periodo__activo=True,
        )
        .first()
    )
    if grupo is None:
        return Response(
            {'detail': 'No existe un grupo activo para el grado y sección seleccionados.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    lapso_solicitado = lapso or enlace.lapso_permitido
    if lapso_solicitado is None:
        return Response(
            {'detail': 'Debe indicar el lapso de calificación que desea consultar.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    periodos_abiertos, error = _validar_ambito_calificacion_publica(
        enlace, grupo=grupo, lapso=lapso_solicitado,
    )
    if error is not None:
        return error
    periodo_calificacion = periodos_abiertos[0]
    lapso = periodo_calificacion.numero_periodo
    criterios = []
    if periodo_calificacion:
        criterios = list(
            CriterioEvaluacion.objects
            .filter(grupo=grupo, periodos_configurados__periodo=periodo_calificacion)
            .distinct()
            .order_by('materia_nombre', 'id')
            .values('id', 'materia_nombre', 'descripcion_criterio')
        )
    inscripciones = list(
        Inscripciones.objects
        .filter(grupo=grupo, estado_inscripcion='Activa')
        .select_related('alumno')
        .order_by('alumno__primer_apellido', 'alumno__primer_nombre')
    )
    alumno_ids = [inscripcion.alumno_id for inscripcion in inscripciones]
    evaluaciones_por_alumno = {alumno_id: [] for alumno_id in alumno_ids}
    evaluaciones = (
        EvaluacionLapsoCriterio.objects
        .filter(
            alumno_id__in=alumno_ids,
            periodo=periodo_calificacion,
            criterio__grupo=grupo,
        )
        .select_related('criterio')
    )
    for evaluacion in evaluaciones:
        evaluaciones_por_alumno[evaluacion.alumno_id].append({
            'id_criterio': evaluacion.criterio_id,
            'materia_nombre': evaluacion.criterio.materia_nombre,
            'indicador': evaluacion.indicador,
            'sugerencias': evaluacion.sugerencias or '',
        })

    constancias_por_alumno = {}
    if periodo_escolar and alumno_ids:
        constancias = ConstanciaProsecucionFinal.objects.filter(
            alumno_id__in=alumno_ids,
            periodo_escolar=periodo_escolar,
        ).order_by('pk')
        for constancia in constancias:
            constancias_por_alumno.setdefault(constancia.alumno_id, constancia)

    estudiantes = []
    for inscripcion in inscripciones:
        alumno = inscripcion.alumno
        evaluaciones_alumno = evaluaciones_por_alumno[alumno.id_alumno]
        constancia = constancias_por_alumno.get(alumno.id_alumno)
        estudiantes.append({
            'id_alumno': alumno.id_alumno,
            'cedula_escolar': alumno.cedula_escolar or '',
            'primer_nombre': alumno.primer_nombre,
            'segundo_nombre': alumno.segundo_nombre or '',
            'primer_apellido': alumno.primer_apellido,
            'segundo_apellido': alumno.segundo_apellido or '',
            'evaluaciones': evaluaciones_alumno,
            'constancia': {
                'grado_cursado': constancia.grado_cursado if constancia else '',
                'literal_final': constancia.literal_final if constancia else '',
                'promovido_al_grado': constancia.promovido_al_grado if constancia else '',
            } if constancia else None,
        })
    return Response({
        'valido': True,
        'token_acceso': enlace.token_acceso,
        'grado': grado_id,
        'seccion': seccion_id,
        'lapso': lapso,
        'periodo_escolar': periodo_escolar,
        'criterios': criterios,
        'total_estudiantes': len(estudiantes),
        'estudiantes': estudiantes,
    }, status=status.HTTP_200_OK)


@swagger_auto_schema(method='post', tags=['Calificación Pública'])
@api_view(['POST'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
@throttle_classes([PublicFormThrottle])
def calificacion_publica_crear_criterio(request):
    """Endpoint público protegido por token para crear un criterio cualitativo en el grupo/lapso."""
    token_valor = (request.data.get('token') or request.query_params.get('token') or '').strip()
    if not token_valor:
        return Response(
            {'detail': 'Token de acceso requerido.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        enlace = CalificacionPublicaEnlace.objects.get(token_acceso=token_valor)
    except CalificacionPublicaEnlace.DoesNotExist:
        return Response(
            {'detail': 'El enlace de calificación pública no existe.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    if not enlace.activo:
        return Response(
            {'detail': 'El formulario de calificación pública se encuentra cerrado temporalmente.'},
            status=status.HTTP_404_NOT_FOUND,
        )

    grado_id = request.data.get('grado') or request.data.get('id_grado')
    seccion_id = request.data.get('seccion') or request.data.get('id_seccion')
    lapso_raw = request.data.get('lapso') or request.data.get('id_periodo')
    if not grado_id or not seccion_id or not lapso_raw:
        return Response(
            {'detail': 'Debe indicar grado, sección y lapso.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        lapso = int(lapso_raw)
    except (TypeError, ValueError):
        return Response(
            {'detail': 'El lapso debe ser un número entero (1, 2 o 3).'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if lapso not in (1, 2, 3):
        return Response(
            {'detail': 'El lapso debe estar entre 1 y 3.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    descripcion = (
        request.data.get('descripcion_criterio')
        or request.data.get('descripcion')
        or request.data.get('nombre')
        or request.data.get('titulo')
        or ''
    )
    materia = request.data.get('materia_nombre') or request.data.get('materia') or 'General'
    if not isinstance(descripcion, str) or not isinstance(materia, str):
        return Response(
            {'detail': 'La descripción del criterio debe ser texto.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    descripcion = descripcion.strip()
    materia = materia.strip() or 'General'
    if not descripcion:
        return Response(
            {'detail': 'La descripción del criterio es obligatoria.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if len(materia) > 100 or len(descripcion) > 255:
        return Response(
            {'detail': 'La descripción admite hasta 255 caracteres y la materia hasta 100.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    grupo = (
        GruposAcademicos.objects
        .select_related('grado__id_nivel', 'seccion', 'nivel', 'periodo')
        .filter(grado_id=grado_id, seccion_id=seccion_id, periodo__activo=True)
        .first()
    )
    if grupo is None:
        return Response(
            {'detail': 'No existe un grupo activo para el grado y sección seleccionados.'},
            status=status.HTTP_404_NOT_FOUND,
        )

    periodos_abiertos, error = _validar_ambito_calificacion_publica(
        enlace, grupo=grupo, lapso=lapso,
    )
    if error is not None:
        return error
    periodo = periodos_abiertos[0]

    criterio, _ = CriterioEvaluacion.objects.get_or_create(
        grupo=grupo,
        descripcion_criterio=descripcion,
        defaults={'materia_nombre': materia},
    )
    _, asignado = CriterioPeriodo.objects.get_or_create(
        criterio=criterio,
        periodo=periodo,
    )
    return Response(
        {
            'id': criterio.id,
            'materia_nombre': criterio.materia_nombre,
            'descripcion_criterio': criterio.descripcion_criterio,
        },
        status=status.HTTP_201_CREATED if asignado else status.HTTP_200_OK,
    )


@swagger_auto_schema(method='post', tags=['Calificación Pública'])
@api_view(['POST'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
@throttle_classes([PublicFormThrottle])
def calificacion_publica_guardar(request):
    """Endpoint público para guardar calificaciones mediante token válido."""
    serializer = CalificacionGuardarInputSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    datos = serializer.validated_data
    token_valor = datos['token']
    grado_id = datos['grado']
    seccion_id = datos['seccion']
    lapso = datos['lapso']
    alumnos_evaluaciones = datos['alumnos_evaluaciones']
    try:
        enlace = CalificacionPublicaEnlace.objects.get(token_acceso=token_valor)
    except CalificacionPublicaEnlace.DoesNotExist:
        return Response(
            {'detail': 'El enlace de calificación pública no existe.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    if not enlace.activo:
        return Response(
            {'detail': 'El formulario de calificación pública se encuentra cerrado temporalmente.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    grupo = (
        GruposAcademicos.objects
        .select_related('grado__id_nivel', 'seccion', 'nivel', 'periodo')
        .filter(
            grado_id=grado_id,
            seccion_id=seccion_id,
            periodo__activo=True,
        )
        .first()
    )
    if grupo is None:
        return Response(
            {'detail': 'No existe un grupo activo para el grado y sección seleccionados.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    periodos_abiertos, error = _validar_ambito_calificacion_publica(
        enlace, grupo=grupo, lapso=lapso,
    )
    if error is not None:
        return error
    periodo = periodos_abiertos[0]
    alumnos_permitidos = set(
        Inscripciones.objects
        .filter(grupo=grupo, estado_inscripcion='Activa')
        .values_list('alumno_id', flat=True)
    )
    criterios_permitidos = set(
        CriterioEvaluacion.objects
        .filter(grupo=grupo, periodos_configurados__periodo=periodo)
        .values_list('id', flat=True)
    )
    if not criterios_permitidos:
        return Response(
            {'detail': 'No hay criterios configurados para este grupo y lapso.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    INDICADORES_VALIDOS = ('PL', 'L', 'PM', 'EP', 'I')
    evaluaciones_normalizadas = []
    for item in alumnos_evaluaciones:
        alumno_id = item.get('alumno_id')
        if alumno_id not in alumnos_permitidos:
            return Response(
                {
                    'detail': f'El alumno con id {alumno_id} no pertenece a esta sección.',
                    'alumno_id': alumno_id,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        for evaluacion in item.get('evaluaciones', []):
            criterio_id = evaluacion.get('id_criterio')
            if criterio_id not in criterios_permitidos:
                return Response(
                    {
                        'detail': f'El criterio con id {criterio_id} no pertenece a esta sección.',
                        'criterio_id': criterio_id,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            indicador = (evaluacion.get('indicador') or '').strip().upper()
            sugerencias = (evaluacion.get('sugerencias') or '').strip() or None
            if indicador and indicador not in INDICADORES_VALIDOS:
                return Response(
                    {
                        'detail': f'Indicador inválido "{indicador}". Use uno de: {", ".join(INDICADORES_VALIDOS)}.',
                        'indicador': indicador,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            evaluaciones_normalizadas.append({
                'alumno_id': alumno_id,
                'criterio_id': criterio_id,
                'indicador': indicador,
                'sugerencias': sugerencias,
            })
    creadas = 0
    actualizadas = 0
    try:
        with transaction.atomic():
            for ev in evaluaciones_normalizadas:
                _, creado = EvaluacionLapsoCriterio.objects.update_or_create(
                    alumno_id=ev['alumno_id'],
                    criterio_id=ev['criterio_id'],
                    periodo_id=periodo.id,
                    defaults={
                        'indicador': ev['indicador'],
                        'sugerencias': ev['sugerencias'],
                    },
                )
                if creado:
                    creadas += 1
                else:
                    actualizadas += 1
    except Exception as exc:
        return Response(
            {'detail': f'Error al guardar las calificaciones: {str(exc)}'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    return Response({
        'detail': 'Calificaciones guardadas correctamente.',
        'periodo_id': periodo.id,
        'numero_periodo': lapso,
        'grado': grado_id,
        'seccion': seccion_id,
        'creadas': creadas,
        'actualizadas': actualizadas,
        'total_evaluaciones': len(evaluaciones_normalizadas),
    }, status=status.HTTP_200_OK)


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


@swagger_auto_schema(tags=['SaaS SuperAdmin'])
class InstitucionesSaaSListCreateAPIView(ListCreateAPIView):
    """
    GET  /api/core/saas/instituciones/ -> Lista todas las instituciones con métricas globales.
    POST /api/core/saas/instituciones/ -> Crea una nueva institución y su admin inicial.
    """

    permission_classes = [EsSuperAdmin]
    pagination_class = None

    def get_queryset(self):
        return Institucion.objects.annotate(
            _total_alumnos=Count('alumnos', distinct=True),
            _total_personal=Count('profesores', distinct=True),
        ).order_by('-fecha_creacion', '-id_institucion')

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return CrearInstitucionConAdminSerializer
        return InstitucionSaaSSerializer


@swagger_auto_schema(tags=['SaaS SuperAdmin'])
class InstitucionSaaSDetailAPIView(RetrieveUpdateAPIView):
    """
    GET/PATCH /api/core/saas/instituciones/<pk>/ -> Edita datos, plan o estado activo.
    """

    permission_classes = [EsSuperAdmin]
    queryset = Institucion.objects.all()
    serializer_class = InstitucionSaaSSerializer
