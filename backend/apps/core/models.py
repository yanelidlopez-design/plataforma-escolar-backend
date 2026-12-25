from django.db import models
from django.contrib.auth.models import BaseUserManager


class UsuariosManager(BaseUserManager):
    """
    Manager personalizado para el modelo Usuarios.
    Hereda de BaseUserManager para obtener los métodos requeridos por Django
    como create_user, create_superuser y get_by_natural_key.
    """
    use_in_migrate = True

    def create_user(self, nombre_usuario, email, clave_hash=None, rol='profesor', activo=True, password=None, **extra_fields):
        """
        Crea y guarda un usuario normal.
        """
        if not nombre_usuario:
            raise ValueError('El nombre de usuario es obligatorio')
        if not email:
            raise ValueError('El correo electrónico es obligatorio')
        email = self.normalize_email(email)
        usuario = self.model(
            nombre_usuario=nombre_usuario,
            email=email,
            rol=rol,
            activo=activo,
            **extra_fields
        )
        # Establecer la contraseña si se proporciona
        if password:
            usuario.set_password(password)
        else:
            usuario.set_password(clave_hash) if clave_hash else None
        usuario.save(using=self._db)
        return usuario

    def create_superuser(self, nombre_usuario, email, clave_hash=None, rol='admin', password=None, **extra_fields):
        """
        Crea y guarda un superusuario.
        """
        usuario = self.create_user(
            nombre_usuario=nombre_usuario,
            email=email,
            clave_hash=clave_hash,
            rol=rol,
            activo=True,
            password=password,
            **extra_fields
        )
        usuario.is_staff = True
        usuario.is_superuser = True
        usuario.save(using=self._db)
        return usuario


class Direcciones(models.Model):
    id_direccion = models.AutoField(primary_key=True, db_column='id_direccion')
    calle = models.CharField(max_length=255)
    ciudad = models.CharField(max_length=100)
    estado = models.CharField(max_length=100)
    referencia = models.TextField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'direcciones'
        verbose_name = 'Dirección'
        verbose_name_plural = 'Direcciones'

    def __str__(self):
        return f"{self.estado}, {self.ciudad} - {self.calle}"


class ConfiguracionPlantel(models.Model):
    id_config = models.AutoField(primary_key=True, db_column='id_config')
    nombre_plantel = models.CharField(max_length=200)
    codigo_estadistico = models.CharField(max_length=50, blank=True, null=True)
    codigo_plantel = models.CharField(max_length=50, blank=True, null=True)
    id_director_actual = models.IntegerField(blank=True, null=True)
    id_subdirector_actual = models.IntegerField(blank=True, null=True)
    codigo_dea = models.CharField(max_length=50, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'configuracion_plantel'
        verbose_name = 'Configuración del Plantel'
        verbose_name_plural = 'Configuración del Plantel'

    def __str__(self):
        return self.nombre_plantel

class PeriodosAcademicos(models.Model):
    id_periodo = models.AutoField(primary_key=True, db_column='id_periodo')
    codigo_periodo = models.CharField(max_length=50, unique=True, db_column='codigo_periodo')
    nombre_periodo = models.CharField(max_length=100, db_column='nombre_periodo')
    fecha_inicio = models.DateField(db_column='fecha_inicio')
    fecha_fin = models.DateField(db_column='fecha_fin')
    activo = models.BooleanField(default=True, db_column='activo')
    institucion = models.ForeignKey(
        'Institucion',
        on_delete=models.PROTECT,
        db_column='id_institucion',
        null=True,
        blank=True,
        default=1,
        db_constraint=False,
    )

    class Meta:
        managed = False
        db_table = 'periodos_academicos'


class NivelesEducativos(models.Model):
    id_nivel = models.AutoField(primary_key=True, db_column='id_nivel')
    nombre_nivel = models.CharField(max_length=100, db_column='nombre_nivel')

    class Meta:
        managed = False
        db_table = 'niveles_educativos'
        verbose_name = 'Nivel Educativo'
        verbose_name_plural = 'Niveles Educativos'

    def __str__(self):
        return self.nombre_nivel


class Turnos(models.Model):
    id_turno = models.AutoField(primary_key=True, db_column='id_turno')
    nombre_turno = models.CharField(max_length=50, db_column='nombre_turno')
    # Nota: Si tu tabla en MySQL tiene hora_inicio y hora_fin, descoméntalas asegurando su db_column:
    # hora_inicio = models.TimeField(db_column='hora_inicio', blank=True, null=True)
    # hora_fin = models.TimeField(db_column='hora_fin', blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'turnos'
        verbose_name = 'Turno'
        verbose_name_plural = 'Turnos'

    def __str__(self):
        return self.nombre_turno


class GradosAcademicos(models.Model):
    id_grado = models.AutoField(primary_key=True, db_column='id_grado')
    id_nivel = models.ForeignKey(
        NivelesEducativos,
        on_delete=models.PROTECT,
        db_column='id_nivel'
    )
    nombre_grado = models.CharField(max_length=100, db_column='nombre_grado')
    orden = models.SmallIntegerField(db_column='orden', null=True, blank=True)
    institucion = models.ForeignKey(
        'Institucion',
        on_delete=models.PROTECT,
        db_column='id_institucion',
        null=True,
        blank=True,
        default=1,
        db_constraint=False,
    )

    class Meta:
        managed = False
        db_table = 'grados_academicos'
        verbose_name = 'Grado Académico'
        verbose_name_plural = 'Grados Académicos'

    def __str__(self):
        return self.nombre_grado


class Secciones(models.Model):
    id_seccion = models.AutoField(primary_key=True, db_column='id_seccion')
    nombre_seccion = models.CharField(max_length=50, db_column='nombre_seccion')

    class Meta:
        managed = False
        db_table = 'secciones'
        verbose_name = 'Sección'
        verbose_name_plural = 'Secciones'

    def __str__(self):
        return self.nombre_seccion

class Usuarios(models.Model):
    ROL_CHOICES = [
        ('admin', 'Administrador'),
        ('profesor', 'Profesor'),
        ('directivo', 'Directivo'),
        ('secretaria', 'Secretaria'),
        ('alumno', 'Alumno'),
        ('demo', 'Modo Exhibición'),
    ]

    id_usuario = models.AutoField(primary_key=True, db_column='id_usuario')
    nombre_usuario = models.CharField(max_length=150, unique=True, db_column='nombre_usuario')
    clave_hash = models.CharField(max_length=255, db_column='clave_hash')
    email = models.EmailField(unique=True, db_column='email')
    rol = models.CharField(max_length=20, choices=ROL_CHOICES, default='profesor', db_column='rol')
    activo = models.BooleanField(default=True, db_column='activo')
    fecha_creacion = models.DateTimeField(auto_now_add=True, db_column='fecha_creacion')
    institucion = models.ForeignKey(
        'Institucion',
        on_delete=models.PROTECT,
        db_column='id_institucion',
        null=True,
        blank=True,
        default=1,
        db_constraint=False,
    )

    objects = UsuariosManager()

    class Meta:
        managed = False
        db_table = 'usuarios'
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'

    def __str__(self):
        return self.nombre_usuario

    # Required for Django authentication
    USERNAME_FIELD = 'nombre_usuario'
    REQUIRED_FIELDS = ['email']

    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False

    @property
    def is_active(self):
        return self.activo

    @property
    def is_staff(self):
        return self.rol == 'admin'

    @property
    def id(self):
        return self.id_usuario

    def check_password(self, raw_password):
        from django.contrib.auth.hashers import check_password
        return check_password(raw_password, self.clave_hash)

    def set_password(self, raw_password):
        from django.contrib.auth.hashers import make_password
        self.clave_hash = make_password(raw_password)


import secrets


class CalificacionPublicaEnlace(models.Model):
    """
    Enlace público para la Carga Pública de Calificaciones.
    Permite a docentes registrar calificaciones cualitativas y constancias
    de prosecución sin iniciar sesión, mediante un enlace tokenizado.

    Reglas de negocio:
    - 'activo' controla si el enlace está habilitado.
    - 'token_acceso' se autogenera con secrets.token_urlsafe(32) si viene vacío.
    - 'lapso_permitido' restringe a un lapso específico (1, 2 o 3) o se deja
      vacío para permitir todos los lapsos.
    """

    LAPSO_CHOICES = [
        (1, 'Primer Lapso'),
        (2, 'Segundo Lapso'),
        (3, 'Tercer Lapso'),
    ]

    id_config = models.AutoField(primary_key=True, db_column='id_config')
    activo = models.BooleanField(default=False, db_column='activo')
    token_acceso = models.CharField(
        max_length=255,
        unique=True,
        db_column='token_acceso',
        blank=True,
    )
    lapso_permitido = models.IntegerField(
        choices=LAPSO_CHOICES,
        blank=True,
        null=True,
        db_column='lapso_permitido',
        help_text='Lapso permitido (1, 2 o 3). Si está vacío, permite todos los lapsos.',
    )
    fecha_creacion = models.DateTimeField(
        auto_now_add=True,
        db_column='fecha_creacion',
    )
    institucion = models.ForeignKey(
        'Institucion',
        on_delete=models.CASCADE,
        db_column='id_institucion',
        null=True,
        blank=True,
        default=1,
    )

    class Meta:
        managed = True
        db_table = 'calificacion_publica_enlace'
        verbose_name = 'Calificación Pública Enlace'
        verbose_name_plural = 'Calificación Pública Enlaces'
        ordering = ['-fecha_creacion']

    def save(self, *args, **kwargs):
        if not self.token_acceso:
            self.token_acceso = secrets.token_urlsafe(32)
        super().save(*args, **kwargs)

    def __str__(self):
        return f'Calificación Pública - {self.token_acceso[:8]}... - {"Activo" if self.activo else "Inactivo"}'


class BuzonSoporte(models.Model):
    """
    Buzón de Sugerencias, Reporte de Averías y Registro de Errores en Producción.
    Permite a usuarios reportar incidencias y al administrador gestionar su resolución.
    """

    TIPO_CHOICES = [
        ('SUGERENCIA', 'Sugerencia de Mejora'),
        ('AVERIA', 'Reporte de Avería / Falla'),
        ('ERROR_SISTEMA', 'Error de Sistema'),
    ]

    ESTADO_CHOICES = [
        ('PENDIENTE', 'Pendiente'),
        ('EN_REVISION', 'En Revisión'),
        ('RESUELTO', 'Resuelto'),
    ]

    id_buzon = models.AutoField(primary_key=True, db_column='id_buzon')
    tipo = models.CharField(
        max_length=20,
        choices=TIPO_CHOICES,
        default='SUGERENCIA',
        db_column='tipo',
    )
    asunto = models.CharField(max_length=200, db_column='asunto')
    descripcion = models.TextField(db_column='descripcion')
    url_origen = models.CharField(
        max_length=500,
        blank=True,
        null=True,
        db_column='url_origen',
    )
    traza_error = models.TextField(
        blank=True,
        null=True,
        db_column='traza_error',
    )
    usuario = models.ForeignKey(
        'Usuarios',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_constraint=False,
        db_column='id_usuario',
    )
    estado = models.CharField(
        max_length=20,
        choices=ESTADO_CHOICES,
        default='PENDIENTE',
        db_column='estado',
    )
    respuesta_admin = models.TextField(
        blank=True,
        null=True,
        db_column='respuesta_admin',
    )
    fecha_creacion = models.DateTimeField(
        auto_now_add=True,
        db_column='fecha_creacion',
    )
    institucion = models.ForeignKey(
        'Institucion',
        on_delete=models.CASCADE,
        db_column='id_institucion',
        null=True,
        blank=True,
        default=1,
    )

    class Meta:
        managed = True
        db_table = 'buzon_soporte'
        verbose_name = 'Buzón de Soporte'
        verbose_name_plural = 'Buzón de Soporte'
        ordering = ['-fecha_creacion']

    def __str__(self):
        return f'{self.get_tipo_display()} - {self.asunto} ({self.get_estado_display()})'


class Institucion(models.Model):
    """
    Entidad raíz multi-tenant. Representa una escuela/plantel educativo
    con su propia suscripción SaaS. Todas las tablas raíz de negocio
    vinculan su id_institucion a esta entidad para aislar datos.
    """

    id_institucion = models.AutoField(primary_key=True, db_column='id_institucion')
    nombre = models.CharField(max_length=200, db_column='nombre')
    codigo_dea = models.CharField(max_length=50, blank=True, null=True, db_column='codigo_dea')
    codigo_estadistico = models.CharField(max_length=50, blank=True, null=True, db_column='codigo_estadistico')
    codigo_plantel = models.CharField(max_length=50, blank=True, null=True, db_column='codigo_plantel')
    municipio = models.CharField(max_length=100, blank=True, null=True, db_column='municipio')
    parroquia = models.CharField(max_length=100, blank=True, null=True, db_column='parroquia')
    cdce_estadal = models.CharField(max_length=200, blank=True, null=True, db_column='cdce_estadal')
    director_nombre = models.CharField(max_length=200, blank=True, null=True, db_column='director_nombre')
    director_cedula = models.CharField(max_length=20, blank=True, null=True, db_column='director_cedula')
    director_cdce_nombre = models.CharField(max_length=200, blank=True, null=True, db_column='director_cdce_nombre')
    director_cdce_cedula = models.CharField(max_length=20, blank=True, null=True, db_column='director_cdce_cedula')
    telefono = models.CharField(max_length=30, blank=True, null=True, db_column='telefono')
    activo = models.BooleanField(default=True, db_column='activo')
    plan = models.CharField(max_length=50, default='ESTANDAR', db_column='plan')
    fecha_creacion = models.DateTimeField(auto_now_add=True, db_column='fecha_creacion')
    fecha_actualizacion = models.DateTimeField(auto_now=True, db_column='fecha_actualizacion')

    class Meta:
        managed = True
        db_table = 'instituciones'
        verbose_name = 'Institución'
        verbose_name_plural = 'Instituciones'

    def __str__(self):
        return self.nombre

