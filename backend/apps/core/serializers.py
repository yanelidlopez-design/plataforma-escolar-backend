from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ObjectDoesNotExist, ValidationError as DjangoValidationError
from django.db import transaction
from .models import (
    Direcciones, ConfiguracionPlantel, PeriodosAcademicos,
    NivelesEducativos, Turnos, GradosAcademicos, Secciones, Usuarios,
    BuzonSoporte, CalificacionPublicaEnlace, Institucion,
)
from apps.personal.models import RegistroPublicoPersonal, Profesores
from apps.academico.models import ConfiguracionInstitucional, Alumnos
from apps.core.services.catalogo_escolar import (
    NIVELES_BASE,
    SECCIONES_BASE,
    asegurar_catalogos_base,
)


def _validate_password(value, user=None):
    try:
        validate_password(value, user=user)
    except DjangoValidationError as error:
        raise serializers.ValidationError(error.messages) from error


# Model Serializers
class DireccionesSerializer(serializers.ModelSerializer):
    class Meta:
        model = Direcciones
        fields = '__all__'

class ConfiguracionPlantelSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConfiguracionPlantel
        fields = '__all__'

class PeriodosAcademicosSerializer(serializers.ModelSerializer):
    class Meta:
        model = PeriodosAcademicos
        fields = '__all__'

class NivelesEducativosSerializer(serializers.ModelSerializer):
    class Meta:
        model = NivelesEducativos
        fields = '__all__'

class TurnosSerializer(serializers.ModelSerializer):
    class Meta:
        model = Turnos
        fields = '__all__'

class GradosAcademicosSerializer(serializers.ModelSerializer):
    class Meta:
        model = GradosAcademicos
        fields = '__all__'

class SeccionesSerializer(serializers.ModelSerializer):
    class Meta:
        model = Secciones
        fields = '__all__'

class UsuariosSerializer(serializers.ModelSerializer):
    clave_hash = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = Usuarios
        fields = '__all__'

    def validate_clave_hash(self, value):
        _validate_password(value)
        return value

    def create(self, validated_data):
        password = validated_data.pop('clave_hash', None)
        if not password:
            raise serializers.ValidationError({
                'clave_hash': 'Debe indicar una contraseña.'
            })
        usuario = Usuarios(**validated_data)
        usuario.set_password(password)
        usuario.save()
        return usuario

    def update(self, instance, validated_data):
        password = validated_data.pop('clave_hash', None)
        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class CambioContrasenaSerializer(serializers.Serializer):
    contrasena_actual = serializers.CharField(write_only=True, trim_whitespace=False)
    contrasena_nueva = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        min_length=8,
    )
    confirmar_contrasena = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        if attrs['contrasena_nueva'] != attrs['confirmar_contrasena']:
            raise serializers.ValidationError({
                'confirmar_contrasena': 'La confirmación no coincide con la nueva contraseña.'
            })
        _validate_password(attrs['contrasena_nueva'], self.context.get('user'))
        return attrs


class RestablecerContrasenaSerializer(serializers.Serializer):
    contrasena_nueva = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        min_length=8,
    )
    confirmar_contrasena = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        if attrs['contrasena_nueva'] != attrs['confirmar_contrasena']:
            raise serializers.ValidationError({
                'confirmar_contrasena': 'La confirmación no coincide con la nueva contraseña.'
            })
        _validate_password(attrs['contrasena_nueva'], self.context.get('user'))
        return attrs


class SolicitarRestablecimientoSerializer(serializers.Serializer):
    email = serializers.EmailField()


class ConfirmarRestablecimientoSerializer(RestablecerContrasenaSerializer):
    uid = serializers.CharField(write_only=True, trim_whitespace=False)
    token = serializers.CharField(write_only=True, trim_whitespace=False)


# JWT Custom Serializer
User = get_user_model()


class BuzonSoporteSerializer(serializers.ModelSerializer):
    """Serializer para el modelo BuzonSoporte."""

    usuario_nombre = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = BuzonSoporte
        fields = [
            'id_buzon',
            'tipo',
            'asunto',
            'descripcion',
            'url_origen',
            'traza_error',
            'usuario',
            'usuario_nombre',
            'estado',
            'respuesta_admin',
            'fecha_creacion',
        ]
        read_only_fields = ['id_buzon', 'fecha_creacion', 'usuario', 'estado', 'respuesta_admin']

    def get_usuario_nombre(self, obj):
        if obj.usuario:
            return obj.usuario.nombre_usuario
        return None


class BuzonSoporteCreateSerializer(serializers.ModelSerializer):
    """Serializer para creación de reportes desde el buzón (público o autenticado)."""

    class Meta:
        model = BuzonSoporte
        fields = ['tipo', 'asunto', 'descripcion', 'url_origen', 'traza_error']


class BuzonSoporteUpdateSerializer(serializers.ModelSerializer):
    """Serializer para actualización por el administrador (estado, respuesta)."""

    class Meta:
        model = BuzonSoporte
        fields = ['estado', 'respuesta_admin']


# ---------------------------------------------------------------------------
# Serializers para Registro Público de Personal
# ---------------------------------------------------------------------------

class RegistroPublicoPersonalSerializer(serializers.ModelSerializer):
    """Serializer de lectura/escritura para enlaces de registro público de personal."""

    id = serializers.IntegerField(source='id_config', read_only=True)

    class Meta:
        model = RegistroPublicoPersonal
        fields = ('id', 'id_config', 'activo', 'token_acceso', 'fecha_creacion')
        read_only_fields = ('id', 'id_config', 'fecha_creacion', 'token_acceso')


class RegistroPublicoPersonalTokenSerializer(serializers.Serializer):
    """Serializer de respuesta para validación pública de token de registro de personal."""

    valido = serializers.BooleanField()
    token_acceso = serializers.CharField()
    activo = serializers.BooleanField()
    nombre_institucion = serializers.CharField()
    municipio = serializers.CharField(allow_null=True, allow_blank=True)
    parroquia = serializers.CharField(allow_null=True, allow_blank=True)
    cdce_estadal = serializers.CharField(allow_null=True, allow_blank=True)
    categorias_validas = serializers.ListField(child=serializers.CharField())
    cargo_opciones = serializers.ListField(child=serializers.DictField())
    estado_civil_opciones = serializers.ListField(child=serializers.CharField())


class RegistroPublicoHijoSerializer(serializers.Serializer):
    """Datos de hijos asociados, como en la ficha administrativa de Personal."""

    primer_nombre = serializers.CharField(
        max_length=100,
        trim_whitespace=True,
        error_messages={
            'required': 'Indique el primer nombre del hijo.',
            'blank': 'El primer nombre del hijo no puede estar vacío.',
        },
    )
    segundo_nombre = serializers.CharField(
        max_length=100, trim_whitespace=True, required=False, allow_blank=True, allow_null=True,
    )
    edad = serializers.IntegerField(
        min_value=0,
        max_value=120,
        error_messages={'required': 'Indique la edad del hijo.'},
    )


class FechaOpcionalField(serializers.DateField):
    def run_validation(self, data=serializers.empty):
        if data == '':
            return None
        return super().run_validation(data)


class EnteroOpcionalField(serializers.IntegerField):
    def run_validation(self, data=serializers.empty):
        if data == '':
            return None
        return super().run_validation(data)


class RegistroPersonalCreateSerializer(serializers.Serializer):
    """Serializer para registro público de personal mediante token válido."""

    cedula = serializers.CharField(max_length=20, trim_whitespace=True)
    primer_nombre = serializers.CharField(max_length=100, trim_whitespace=True)
    segundo_nombre = serializers.CharField(
        max_length=100, trim_whitespace=True, required=False, allow_blank=True, allow_null=True,
    )
    primer_apellido = serializers.CharField(max_length=100, trim_whitespace=True)
    segundo_apellido = serializers.CharField(
        max_length=100, trim_whitespace=True, required=False, allow_blank=True, allow_null=True,
    )
    telefono = serializers.CharField(
        max_length=20, trim_whitespace=True, required=False, allow_blank=True, allow_null=True,
    )
    correo = serializers.EmailField(
        max_length=200, trim_whitespace=True, required=False, allow_blank=True, allow_null=True,
    )
    cargo = serializers.ChoiceField(choices=Profesores.CARGO_CHOICES)
    codigo_cargo = serializers.CharField(
        max_length=50, trim_whitespace=True, required=False, allow_blank=True, allow_null=True,
    )
    categoria = serializers.CharField(
        max_length=50, trim_whitespace=True, required=False, allow_blank=True, allow_null=True,
    )
    fecha_nacimiento = FechaOpcionalField(required=False, allow_null=True)
    talla_zapato = serializers.CharField(
        max_length=20, trim_whitespace=True, required=False, allow_blank=True, allow_null=True,
    )
    talla_camisa = serializers.CharField(
        max_length=20, trim_whitespace=True, required=False, allow_blank=True, allow_null=True,
    )
    talla_pantalon = serializers.CharField(
        max_length=20, trim_whitespace=True, required=False, allow_blank=True, allow_null=True,
    )
    estado_civil = serializers.ChoiceField(
        choices=Profesores.ESTADO_CIVIL_CHOICES,
        required=False,
        allow_blank=True,
        allow_null=True,
    )
    numero_hijos = EnteroOpcionalField(
        required=False,
        allow_null=True,
        min_value=0,
        max_value=2147483647,
    )
    dependencia = serializers.CharField(
        max_length=150, trim_whitespace=True, required=False, allow_blank=True, allow_null=True,
    )
    codigo_dependencia = serializers.CharField(
        max_length=50, trim_whitespace=True, required=False, allow_blank=True, allow_null=True,
    )
    titulo = serializers.CharField(
        max_length=200, trim_whitespace=True, required=False, allow_blank=True, allow_null=True,
    )
    especialidad = serializers.CharField(
        max_length=200, trim_whitespace=True, required=False, allow_blank=True, allow_null=True,
    )
    fecha_ingreso_ministerio = FechaOpcionalField(required=False, allow_null=True)
    fecha_ingreso_institucion = FechaOpcionalField(required=False, allow_null=True)
    direccion = serializers.CharField(
        trim_whitespace=True, required=False, allow_blank=True, allow_null=True,
    )
    hijos = RegistroPublicoHijoSerializer(many=True, required=False)

    def validate(self, attrs):
        hijos = attrs.get('hijos', [])
        numero_hijos = attrs.get('numero_hijos')
        if hijos and numero_hijos is None:
            raise serializers.ValidationError({
                'numero_hijos': 'Indique el número de hijos para guardar sus datos.',
            })
        if numero_hijos is not None and len(hijos) > numero_hijos:
            raise serializers.ValidationError({
                'hijos': 'No puede registrar más detalles que el número de hijos indicado.',
            })
        return attrs


# ---------------------------------------------------------------------------
# Serializers para Calificación Pública Enlace
# ---------------------------------------------------------------------------

class CalificacionPublicaEnlaceSerializer(serializers.ModelSerializer):
    """Serializer de lectura/escritura para enlaces de calificación pública."""

    id = serializers.IntegerField(source='id_config', read_only=True)

    class Meta:
        model = CalificacionPublicaEnlace
        fields = (
            'id', 'id_config', 'activo', 'token_acceso',
            'lapso_permitido', 'fecha_creacion',
        )
        read_only_fields = ('id', 'id_config', 'fecha_creacion', 'token_acceso')


class CalificacionPublicaTokenSerializer(serializers.Serializer):
    """Serializer de respuesta para validación pública de token de calificaciones."""

    valido = serializers.BooleanField()
    token_acceso = serializers.CharField()
    activo = serializers.BooleanField()
    lapso_permitido = serializers.IntegerField(required=False, allow_null=True)
    nombre_institucion = serializers.CharField()
    municipio = serializers.CharField(allow_null=True, allow_blank=True)
    parroquia = serializers.CharField(allow_null=True, allow_blank=True)
    cdce_estadal = serializers.CharField(allow_null=True, allow_blank=True)
    periodo_escolar = serializers.CharField(allow_null=True, allow_blank=True)
    grados_disponibles = serializers.ListField(child=serializers.DictField())
    criterios_por_grado = serializers.ListField(child=serializers.DictField())
    indicadores_validos = serializers.ListField(child=serializers.CharField())


class CalificacionEstudiantePublicoSerializer(serializers.Serializer):
    """Serializer para un estudiante con sus evaluaciones ya guardadas."""

    id_alumno = serializers.IntegerField()
    cedula_escolar = serializers.CharField(allow_null=True, allow_blank=True)
    primer_nombre = serializers.CharField()
    segundo_nombre = serializers.CharField(allow_null=True, allow_blank=True)
    primer_apellido = serializers.CharField()
    segundo_apellido = serializers.CharField(allow_null=True, allow_blank=True)
    evaluaciones = serializers.ListField(child=serializers.DictField())


class CalificacionGuardarInputSerializer(serializers.Serializer):
    """Serializer para guardar calificaciones públicas mediante token."""

    token = serializers.CharField(max_length=255, trim_whitespace=True)
    grado = serializers.CharField(max_length=100, trim_whitespace=True)
    seccion = serializers.CharField(max_length=50, trim_whitespace=True)
    lapso = serializers.IntegerField(min_value=1, max_value=3)
    alumnos_evaluaciones = serializers.ListField(
        child=serializers.DictField(),
        max_length=100,
    )


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """
    Serializer JWT personalizado para el modelo core.Usuarios.

    Acepta la clave 'username' (que el frontend envía) y también 'nombre_usuario'.
    Busca el usuario por nombre_usuario o por email (ambos son únicos en Usuarios).
    Verifica la contraseña con check_password y construye el token directamente,
    sin volver a llamar a authenticate() del padre (que buscaría en auth.User).

    Multi-tenant: inyecta 'institucion_id', 'institucion_nombre' y 'es_superadmin'
    en el token y en la respuesta de login. Rechaza el acceso si la institución
    del usuario está suspendida (institucion.activo = False) y el usuario no es
    SUPERADMIN.
    """

    def validate(self, attrs):
        username = attrs.get('username') or attrs.get('nombre_usuario')
        password = attrs.get('password')

        if not username or not password:
            raise serializers.ValidationError(
                {'detail': 'Username and password are required'}
            )

        # Buscar por nombre_usuario primero, luego por email como fallback
        user = None
        try:
            user = Usuarios.objects.get(nombre_usuario=username)
        except Usuarios.DoesNotExist:
            try:
                user = Usuarios.objects.get(email=username)
            except Usuarios.DoesNotExist:
                pass

        if not user or not user.check_password(password) or not user.activo:
            from rest_framework.exceptions import AuthenticationFailed
            raise AuthenticationFailed('Invalid credentials')

        # Multi-tenant: validar que la institución no esté suspendida
        # (salvo que el usuario sea SUPERADMIN)
        es_superadmin = (
            user.rol == 'SUPERADMIN' or getattr(user, 'is_superuser', False)
        )
        institucion = getattr(user, 'institucion', None)
        if institucion is not None and not institucion.activo and not es_superadmin:
            raise serializers.ValidationError(
                {'detail': (
                    'El acceso para esta institución educativa se encuentra '
                    'suspendido. Contacte al soporte de G.A.A.E.'
                )}
            )

        self.user = user
        refresh = self.get_token(self.user)
        data = {}
        data['refresh'] = str(refresh)
        data['access'] = str(refresh.access_token)
        return data

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)

        # Multi-tenant: claims del token
        institucion = getattr(user, 'institucion', None)
        institucion_id = getattr(institucion, 'id_institucion', None) or 1
        institucion_nombre = (
            getattr(institucion, 'nombre', None)
            or 'Gestión Académica y Administrativa Escolar'
        )
        es_superadmin = (
            user.rol == 'SUPERADMIN' or getattr(user, 'is_superuser', False)
        )

        token['institucion_id'] = institucion_id
        token['institucion_nombre'] = institucion_nombre
        token['es_superadmin'] = bool(es_superadmin)
        token['rol'] = user.rol

        return token


class InstitucionSaaSSerializer(serializers.ModelSerializer):
    """Serializador de lectura/actualización de instituciones para SuperAdmin."""

    total_alumnos = serializers.SerializerMethodField()
    total_personal = serializers.SerializerMethodField()

    class Meta:
        model = Institucion
        fields = [
            'id_institucion',
            'nombre',
            'codigo_dea',
            'codigo_plantel',
            'municipio',
            'parroquia',
            'cdce_estadal',
            'director_nombre',
            'director_cedula',
            'telefono',
            'activo',
            'plan',
            'fecha_creacion',
            'total_alumnos',
            'total_personal',
        ]
        read_only_fields = ('id_institucion', 'fecha_creacion', 'total_alumnos', 'total_personal')

    def get_total_alumnos(self, obj):
        anotado = getattr(obj, '_total_alumnos', None)
        if anotado is not None:
            return anotado
        return Alumnos.objects.filter(institucion_id=obj.pk).count()

    def get_total_personal(self, obj):
        anotado = getattr(obj, '_total_personal', None)
        if anotado is not None:
            return anotado
        return Profesores.objects.filter(institucion_id=obj.pk).count()


class MiInstitucionSerializer(serializers.ModelSerializer):
    configuracion_completa = serializers.SerializerMethodField()

    class Meta:
        model = Institucion
        fields = [
            'id_institucion',
            'nombre',
            'codigo_dea',
            'codigo_estadistico',
            'codigo_plantel',
            'municipio',
            'parroquia',
            'cdce_estadal',
            'director_nombre',
            'director_cedula',
            'director_cdce_nombre',
            'director_cdce_cedula',
            'telefono',
            'configuracion_completa',
        ]
        read_only_fields = ('id_institucion', 'configuracion_completa')

    def get_configuracion_completa(self, obj):
        return bool(
            str(obj.codigo_dea or '').strip()
            and str(obj.municipio or '').strip()
            and str(obj.director_nombre or '').strip()
        )


class CrearInstitucionConAdminSerializer(serializers.Serializer):
    """Crea una nueva institución junto con su primer usuario Administrador."""

    nombre = serializers.CharField(max_length=200)
    codigo_dea = serializers.CharField(max_length=50, required=False, allow_blank=True, allow_null=True)
    codigo_plantel = serializers.CharField(max_length=50, required=False, allow_blank=True, allow_null=True)
    municipio = serializers.CharField(max_length=100, required=False, allow_blank=True, allow_null=True)
    parroquia = serializers.CharField(max_length=100, required=False, allow_blank=True, allow_null=True)
    cdce_estadal = serializers.CharField(max_length=200, required=False, allow_blank=True, allow_null=True)
    director_nombre = serializers.CharField(max_length=200, required=False, allow_blank=True, allow_null=True)
    director_cedula = serializers.CharField(max_length=20, required=False, allow_blank=True, allow_null=True)
    telefono = serializers.CharField(max_length=30, required=False, allow_blank=True, allow_null=True)
    plan = serializers.CharField(max_length=50, required=False, default='ESTANDAR')
    activo = serializers.BooleanField(required=False, default=True)
    niveles = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list(NIVELES_BASE),
    )
    secciones = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list(SECCIONES_BASE),
    )
    periodo_inicial = serializers.CharField(max_length=50, required=False, default='2026-2027')

    admin_nombre_usuario = serializers.CharField(max_length=150)
    admin_email = serializers.EmailField()
    admin_password = serializers.CharField(write_only=True)

    def validate_admin_nombre_usuario(self, value):
        if Usuarios.objects.filter(nombre_usuario=value).exists():
            raise serializers.ValidationError('Ya existe un usuario con ese nombre de usuario.')
        return value

    def validate_admin_email(self, value):
        if Usuarios.objects.filter(email=value).exists():
            raise serializers.ValidationError('Ya existe un usuario con ese correo electrónico.')
        return value

    def validate_admin_password(self, value):
        _validate_password(value)
        return value

    def create(self, validated_data):
        admin_username = validated_data.pop('admin_nombre_usuario')
        admin_email = validated_data.pop('admin_email')
        admin_password = validated_data.pop('admin_password')
        niveles = validated_data.pop('niveles')
        secciones = validated_data.pop('secciones')
        periodo_inicial = validated_data.pop('periodo_inicial')

        with transaction.atomic():
            institucion = Institucion.objects.create(**validated_data)
            usuario = Usuarios(
                nombre_usuario=admin_username,
                email=admin_email,
                clave_hash='placeholder',
                rol='ADMINISTRADOR',
                activo=True,
                institucion=institucion,
            )
            usuario.set_password(admin_password)
            usuario.save()

        asegurar_catalogos_base(
            institucion.id_institucion,
            niveles=niveles,
            secciones=secciones,
            periodo_nombre=periodo_inicial,
        )

        self._admin_creado = usuario
        return institucion

    def to_representation(self, instance):
        data = InstitucionSaaSSerializer(instance).data
        admin = getattr(self, '_admin_creado', None)
        if admin is not None:
            data['admin_creado'] = {
                'id_usuario': admin.id_usuario,
                'nombre_usuario': admin.nombre_usuario,
                'email': admin.email,
                'rol': admin.rol,
            }
        return data


class CustomBackend(ModelBackend):
    """
    Backend de autenticación personalizado que trabaja con el modelo Usuarios
    (core.Usuarios) en lugar de auth.User.
    """
    def authenticate(self, request, username=None, password=None, **kwargs):
        try:
            # USERNAME_FIELD para Usuarios es 'nombre_usuario' o 'email'
            user = None
            if username:
                # Primero intentar por nombre_usuario
                try:
                    user = Usuarios.objects.get(nombre_usuario=username)
                except Usuarios.DoesNotExist:
                    # Si no, intentar por email
                    try:
                        user = Usuarios.objects.get(email=username)
                    except Usuarios.DoesNotExist:
                        user = None
        except ObjectDoesNotExist:
            return None

        if user and user.check_password(password) and user.activo and self.user_can_authenticate(user):
            return user
        return None
