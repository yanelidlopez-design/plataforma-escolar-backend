import hashlib
import secrets

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator

from django.db import models
from django.utils import timezone


def generar_nombre_unico_archivo(instance, filename):
    # Se usa MD5 exclusivamente para acortar el nombre (no para fines criptográficos)
    hash_txt = hashlib.md5(filename.encode('utf-8'), usedforsecurity=False).hexdigest()
    return f"tareas/{hash_txt}_{filename}"


class Alumnos(models.Model):
    id_alumno = models.AutoField(primary_key=True, db_column='id_alumno')
    id_usuario = models.ForeignKey(
        'core.Usuarios',
        on_delete=models.SET_NULL,
        db_column='id_usuario',
        blank=True,
        null=True
    )
    institucion = models.ForeignKey(
        'core.Institucion',
        on_delete=models.PROTECT,
        db_column='id_institucion',
        null=True,
        blank=True,
        default=1,
        db_constraint=False,
    )
    id_direccion_residencia = models.ForeignKey(
        'core.Direcciones',
        on_delete=models.SET_NULL,
        db_column='id_direccion_residencia',
        blank=True,
        null=True
    )
    # Profesor encargado (Docente Guía) asignado directamente al alumno.
    id_profesor_encargado = models.ForeignKey(
        'personal.Profesores',
        on_delete=models.SET_NULL,
        db_column='id_profesor_encargado',
        blank=True,
        null=True,
        related_name='alumnos_asignados'
    )
    primer_nombre = models.CharField(max_length=150, db_column='primer_nombre')
    segundo_nombre = models.CharField(max_length=150, blank=True, null=True, db_column='segundo_nombre')
    primer_apellido = models.CharField(max_length=150, db_column='primer_apellido')
    segundo_apellido = models.CharField(max_length=150, blank=True, null=True, db_column='segundo_apellido')
    tipo_documento_identidad = models.CharField(max_length=50, db_column='tipo_documento_identidad')
    numero_documento_identidad = models.CharField(max_length=30, unique=True, db_column='numero_documento_identidad')
    cedula_escolar = models.CharField(max_length=30, blank=True, null=True, unique=True, db_column='cedula_escolar')
    fecha_nacimiento = models.DateField(db_column='fecha_nacimiento')
    genero = models.CharField(max_length=50, db_column='genero')
    lugar_nacimiento = models.CharField(max_length=255, blank=True, null=True, db_column='lugar_nacimiento')
    nacionalidad = models.CharField(max_length=100, blank=True, null=True, db_column='nacionalidad')
    carnet_patria_codigo = models.CharField(max_length=50, blank=True, null=True, db_column='carnet_patria_codigo')
    carnet_patria_serial = models.CharField(max_length=50, blank=True, null=True, db_column='carnet_patria_serial')
    numero_cuenta = models.CharField(max_length=30, blank=True, null=True, db_column='numero_cuenta')
    tipo_cuenta = models.CharField(max_length=20, blank=True, null=True, db_column='tipo_cuenta')
    banco = models.CharField(max_length=100, blank=True, null=True, db_column='banco')
    entidad_federal_nacimiento = models.CharField(max_length=100, blank=True, null=True, db_column='entidad_federal_nacimiento')
    municipio_nacimiento = models.CharField(max_length=100, blank=True, null=True, db_column='municipio_nacimiento')
    parroquia_nacimiento = models.CharField(max_length=100, blank=True, null=True, db_column='parroquia_nacimiento')
    condicion_fisica = models.TextField(blank=True, null=True, db_column='condicion_fisica')
    grupo_sanguineo = models.CharField(max_length=10, blank=True, null=True, db_column='grupo_sanguineo')
    apoyo_escolar = models.BooleanField(default=False, db_column='apoyo_escolar')
    vacunas_completas = models.BooleanField(default=False, db_column='vacunas_completas')
    alergico_a = models.TextField(blank=True, null=True, db_column='alergico_a')
    tratamiento_medico = models.TextField(blank=True, null=True, db_column='tratamiento_medico')
    peso_kg = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True, db_column='peso_kg')
    talla_cm = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True, db_column='talla_cm')
    talla_camisa = models.CharField(max_length=20, blank=True, null=True, db_column='talla_camisa')
    talla_pantalon = models.CharField(max_length=20, blank=True, null=True, db_column='talla_pantalon')
    talla_zapato = models.CharField(max_length=20, blank=True, null=True, db_column='talla_zapato')
    estado_civil_padres = models.CharField(max_length=50, blank=True, null=True, db_column='estado_civil_padres')
    ingreso_familiar = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, db_column='ingreso_familiar')
    profesion_madre = models.CharField(max_length=150, blank=True, null=True, db_column='profesion_madre')
    profesion_padre = models.CharField(max_length=150, blank=True, null=True, db_column='profesion_padre')
    tipo_vivienda = models.CharField(max_length=50, blank=True, null=True, db_column='tipo_vivienda')
    numero_hermanos = models.IntegerField(blank=True, null=True, db_column='numero_hermanos')
    numero_en_el_planter = models.IntegerField(blank=True, null=True, db_column='numero_en_el_planter')
    discapacidad = models.BooleanField(default=False, db_column='discapacidad')
    tipo_discapacidad = models.TextField(blank=True, null=True, db_column='tipo_discapacidad')
    observaciones = models.TextField(blank=True, null=True, db_column='observaciones')
    fecha_inscripcion_inicial = models.DateField(db_column='fecha_inscripcion_inicial')
    fecha_egreso = models.DateField(blank=True, null=True, db_column='fecha_egreso')
    repitiente = models.BooleanField(default=False, db_column='repitiente')
    estatus_general = models.CharField(max_length=50, db_column='estatus_general')

    class Meta:
        managed = False
        db_table = 'alumnos'
        verbose_name = 'Alumno'
        verbose_name_plural = 'Alumnos'

    def __str__(self):
        return f"{self.primer_nombre} {self.primer_apellido} - C.E.: {self.cedula_escolar}"


class GruposAcademicos(models.Model):
    id_grupo = models.AutoField(primary_key=True, db_column='id_grupo')
    periodo = models.ForeignKey('core.PeriodosAcademicos', on_delete=models.PROTECT, db_column='id_periodo')
    nivel = models.ForeignKey('core.NivelesEducativos', on_delete=models.PROTECT, db_column='id_nivel', blank=True, null=True)
    grado = models.ForeignKey('core.GradosAcademicos', on_delete=models.PROTECT, db_column='id_grado')
    seccion = models.ForeignKey('core.Secciones', on_delete=models.PROTECT, db_column='id_seccion')
    turno = models.ForeignKey('core.Turnos', on_delete=models.PROTECT, db_column='id_turno')
    profesor_director = models.ForeignKey('personal.Profesores', on_delete=models.SET_NULL, db_column='id_profesor_principal', blank=True, null=True)
    cupo_maximo = models.IntegerField(default=30, db_column='cupo_maximo')
    institucion = models.ForeignKey(
        'core.Institucion',
        on_delete=models.PROTECT,
        db_column='id_institucion',
        null=True,
        blank=True,
        default=1,
        db_constraint=False,
    )

    class Meta:
        managed = False
        db_table = 'grupos_academicos'
        verbose_name = 'Grupo Académico'
        verbose_name_plural = 'Grupos Académicos'

    def __str__(self):
        return f"{self.grado.nombre_grado} '{self.seccion.nombre_seccion}' - {self.periodo.nombre_periodo}"


class Inscripciones(models.Model):
    ESTADO_CHOICES = [
        ('Activa', 'Activa'),
        ('Retirado', 'Retirado'),
        ('Graduado', 'Graduado'),
    ]

    id_inscripcion = models.AutoField(primary_key=True, db_column='id_inscripcion')
    # CASCADE alineado con la FK legacy fk_inscripcion_id_alumno (DELETE_RULE=CASCADE):
    # eliminar un alumno borra su historial (inscripciones -> calificaciones, asistencias).
    alumno = models.ForeignKey('Alumnos', on_delete=models.CASCADE, db_column='id_alumno', related_name='inscripciones')
    grupo = models.ForeignKey(GruposAcademicos, on_delete=models.PROTECT, db_column='id_grupo')
    fecha_inscripcion = models.DateTimeField(blank=True, null=True, db_column='fecha_inscripcion')
    estado_inscripcion = models.CharField(max_length=50, choices=ESTADO_CHOICES, default='Activa', db_column='estado_inscripcion')
    monto_pago = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, db_column='monto_pago')
    referencia_bancaria = models.CharField(max_length=100, blank=True, null=True, db_column='referencia_bancaria')

    class Meta:
        managed = False
        db_table = 'inscripciones'
        verbose_name = 'Inscripción'
        verbose_name_plural = 'Inscripciones'

    def __str__(self):
        return f"Inscripción #{self.id_inscripcion} - {self.alumno.primer_nombre} {self.alumno.primer_apellido}"


class Calificaciones(models.Model):
    id_calificacion = models.AutoField(primary_key=True, db_column='id_calificacion')
    inscripcion = models.ForeignKey(Inscripciones, on_delete=models.CASCADE, db_column='id_inscripcion')
    profesor = models.ForeignKey('personal.Profesores', on_delete=models.SET_NULL, db_column='id_profesor', blank=True, null=True)
    calificacion = models.CharField(max_length=50, blank=True, null=True, db_column='calificacion')
    fecha_registro = models.DateTimeField(blank=True, null=True, db_column='fecha_registro')

    class Meta:
        managed = False
        db_table = 'calificaciones'
        verbose_name = 'Calificación'
        verbose_name_plural = 'Calificaciones'

    def __str__(self):
        return f"Calificación: {self.calificacion} - Alumno: {self.inscripcion.alumno.primer_nombre} {self.inscripcion.alumno.primer_apellido}"

class Asistencias(models.Model):
    ESTADO_CHOICES = [
        ('P', 'Presente'),
        ('A', 'Ausente'),
        ('J', 'Justificado'),
    ]

    id_asistencia = models.AutoField(primary_key=True, db_column='id_asistencia')
    fecha = models.DateField(db_column='fecha')
    alumno = models.ForeignKey(Alumnos, on_delete=models.CASCADE, db_column='id_alumno')
    grupo = models.ForeignKey(GruposAcademicos, on_delete=models.CASCADE, db_column='id_grupo')
    estado = models.CharField(max_length=1, choices=ESTADO_CHOICES, db_column='estado')
    observaciones = models.TextField(blank=True, null=True, db_column='observaciones')
    profesor_registro = models.ForeignKey('personal.Profesores', on_delete=models.SET_NULL, db_column='id_profesor_registro', blank=True, null=True)
    fecha_registro = models.DateTimeField(auto_now_add=True, db_column='fecha_registro')

    class Meta:
        managed = False
        db_table = 'asistencias'
        verbose_name = 'Asistencia'
        verbose_name_plural = 'Asistencias'
        unique_together = [('fecha', 'alumno', 'grupo')]

    def __str__(self):
        return f"{self.alumno.primer_nombre} {self.alumno.primer_apellido} - {self.fecha} - {self.get_estado_display()}"


class Reporte(models.Model):
    ESTADO_CHOICES = [
        ('Procesando', 'Procesando'),
        ('Completado', 'Completado'),
        ('Error', 'Error'),
    ]

    id = models.CharField(max_length=32, primary_key=True)
    modulo = models.CharField(max_length=50)
    formato = models.CharField(max_length=20)
    estado = models.CharField(
        max_length=20,
        choices=ESTADO_CHOICES,
        default='Procesando',
    )
    archivo = models.FileField(upload_to='exports/', blank=True)
    error = models.TextField(blank=True, default='')
    parametros = models.JSONField(default=dict, blank=True)
    tamanio_bytes = models.PositiveBigIntegerField(blank=True, null=True)
    alumno = models.ForeignKey(
        Alumnos,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        db_constraint=False,
        related_name='reportes',
    )
    generado_por = models.ForeignKey(
        'personal.Profesores',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        db_constraint=False,
        related_name='reportes_generados',
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    fecha_completado = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = 'reportes'
        ordering = ['-fecha_creacion']
        verbose_name = 'Reporte'
        verbose_name_plural = 'Reportes'

    def __str__(self):
        return f'{self.modulo}/{self.formato} - {self.estado}'


class PeriodoInscripcion(models.Model):
    """
    Control dinámico del periodo de inscripciones externas.

    La tabla es administrada por Django (managed=True por defecto) y se
    materializa físicamente en MariaDB como 'periodo_inscripcion'.

    Reglas de negocio:
    - 'activo_manual' tiene prioridad absoluta sobre el calendario.
    - 'token_acceso' se autogenera con secrets.token_urlsafe(32) si viene vacío.
    """

    nombre = models.CharField(
        max_length=100,
        default="Inscripciones Año Escolar",
        db_column='nombre',
    )
    fecha_inicio = models.DateTimeField(db_column='fecha_inicio')
    fecha_fin = models.DateTimeField(db_column='fecha_fin')
    activo_manual = models.BooleanField(
        default=True,
        db_column='activo_manual',
        help_text="Switch/botón de la interfaz. Prioridad absoluta sobre el calendario.",
    )
    token_acceso = models.CharField(
        max_length=64,
        unique=True,
        editable=False,
        db_column='token_acceso',
        help_text="Token alfanumérico seguro para URL de acceso público.",
    )
    institucion = models.ForeignKey(
        'core.Institucion',
        on_delete=models.CASCADE,
        db_column='id_institucion',
        null=True,
        blank=True,
        default=1,
    )

    class Meta:
        db_table = 'periodo_inscripcion'
        verbose_name = 'Periodo de Inscripción'
        verbose_name_plural = 'Periodos de Inscripción'

    def save(self, *args, **kwargs):
        if not self.token_acceso:
            self.token_acceso = secrets.token_urlsafe(32)
        super().save(*args, **kwargs)

    def esta_disponible(self):
        """
        Retorna True si el periodo está abierto para inscripciones.

        Regla estricta:
        1. Si activo_manual es False -> retorna False inmediatamente
           (prioridad absoluta del switch manual).
        2. Si activo_manual es True -> valida que now() esté entre
           fecha_inicio y fecha_fin.
        """
        if not self.activo_manual:
            return False

        ahora = timezone.now()
        return self.fecha_inicio <= ahora <= self.fecha_fin

    def __str__(self):
        return f"PeriodoInscripcion #{self.pk} - {self.nombre}"


class PeriodoCalificacion(models.Model):
    """
    Lapso de calificaciones del Sistema de Boletas Consolidadas de Tres Lapsos.

    La tabla es administrada por Django (managed=True por defecto) y se
    materializa físicamente en MariaDB como 'periodo_calificacion'.

    Reglas de negocio:
    - 'numero_periodo' es único: 1=Diciembre, 2=Abril, 3=Julio.
    - 'token_acceso' se autogenera con secrets.token_urlsafe(32) si viene vacío
      y alimenta la URL de carga de notas de los docentes.
    """

    NUMERO_PERIODO_CHOICES = [
        (1, 'Diciembre'),
        (2, 'Abril'),
        (3, 'Julio'),
    ]

    numero_periodo = models.IntegerField(
        choices=NUMERO_PERIODO_CHOICES,
        unique=True,
        db_column='numero_periodo',
        help_text="Lapso del año escolar: 1=Diciembre, 2=Abril, 3=Julio.",
    )
    fecha_limite = models.DateTimeField(
        db_column='fecha_limite',
        help_text="Fecha y hora límite para que los profesores carguen las notas.",
    )
    activo_manual = models.BooleanField(
        default=True,
        db_column='activo_manual',
        help_text="Switch de la interfaz de administración.",
    )
    token_acceso = models.CharField(
        max_length=64,
        unique=True,
        editable=False,
        db_column='token_acceso',
        help_text="Token seguro para la URL de acceso de los docentes.",
    )
    institucion = models.ForeignKey(
        'core.Institucion',
        on_delete=models.CASCADE,
        db_column='id_institucion',
        null=True,
        blank=True,
        default=1,
    )

    class Meta:
        db_table = 'periodo_calificacion'
        verbose_name = 'Periodo de Calificación'
        verbose_name_plural = 'Periodos de Calificación'

    def save(self, *args, **kwargs):
        if not self.token_acceso:
            self.token_acceso = secrets.token_urlsafe(32)
        super().save(*args, **kwargs)

    def esta_abierto(self):
        """
        Indica si el lapso admite la carga de notas por parte de los docentes.

        Regla estricta:
        1. Si activo_manual es False (switch de la interfaz administrativa
           apagado) → retorna False inmediatamente.
        2. Si now() superó la fecha_limite → retorna False.
        """
        if not self.activo_manual:
            return False
        return timezone.now() <= self.fecha_limite

    def __str__(self):
        return f"PeriodoCalificacion #{self.pk} - {self.get_numero_periodo_display()}"




class CriterioEvaluacion(models.Model):
    """
    Criterio cualitativo dinámico que cada docente agrega a su grupo/materia.
    Sin límite fijo de criterios por grupo.
    """

    grupo = models.ForeignKey(
        GruposAcademicos,
        on_delete=models.CASCADE,
        db_column='id_grupo_academico',
    )
    materia_nombre = models.CharField(
        max_length=100,
        db_column='materia_nombre',
        help_text='Ej: Matemática, Lengua, etc.',
    )
    descripcion_criterio = models.CharField(
        max_length=255,
        db_column='descripcion_criterio',
        help_text='Ej: "Muestra fluidez en la lectura comprensiva".',
    )

    class Meta:
        db_table = 'criterio_evaluacion'
        verbose_name = 'Criterio de Evaluación'
        verbose_name_plural = 'Criterios de Evaluación'

    def __str__(self):
        return f"{self.materia_nombre} - {self.descripcion_criterio[:50]}"


class CriterioPeriodo(models.Model):
    """Asocia un criterio de una sección con un lapso concreto."""

    criterio = models.ForeignKey(
        CriterioEvaluacion,
        on_delete=models.CASCADE,
        db_column='id_criterio',
        related_name='periodos_configurados',
    )
    periodo = models.ForeignKey(
        PeriodoCalificacion,
        on_delete=models.CASCADE,
        db_column='id_periodo',
        related_name='criterios_configurados',
    )

    class Meta:
        db_table = 'criterio_periodo'
        unique_together = ('criterio', 'periodo')


class EvaluacionLapsoCriterio(models.Model):
    """
    Resultado cualitativo por alumno, criterio y lapso.
    Almacena el indicador (PL/L/PM/EP/I) y sugerencias del docente.
    """

    INDICADOR_CHOICES = [
        ('PL', 'Plenamente Logrado'),
        ('L', 'Logrado'),
        ('PM', 'Por Mejorar'),
        ('EP', 'En Proceso'),
        ('I', 'Iniciado'),
    ]

    alumno = models.ForeignKey(
        Alumnos,
        on_delete=models.CASCADE,
        db_column='id_alumno',
    )
    criterio = models.ForeignKey(
        'CriterioEvaluacion',
        on_delete=models.CASCADE,
        db_column='id_criterio',
        related_name='evaluacionlapso',
    )
    periodo = models.ForeignKey(
        PeriodoCalificacion,
        on_delete=models.PROTECT,
        db_column='id_periodo',
    )
    indicador = models.CharField(
        max_length=2,
        db_column='indicador',
        choices=INDICADOR_CHOICES,
    )
    sugerencias = models.TextField(
        blank=True,
        null=True,
        db_column='sugerencias',
        help_text='Sugerencias del docente para el informe.',
    )

    class Meta:
        db_table = 'evaluacion_lapso_criterio'
        verbose_name = 'Evaluación de Lapso por Criterio'
        verbose_name_plural = 'Evaluaciones de Lapso por Criterio'
        unique_together = ('alumno', 'criterio', 'periodo')

    def __str__(self):
        return (
            f"{self.alumno} - {self.criterio} - "
            f"Periodo {self.periodo.numero_periodo} ({self.get_indicador_display()})"
        )


class AprendizajeAlcanzado(models.Model):
    """Aprendizaje individual con indicador por alumno y lapso."""

    INDICADOR_CHOICES = EvaluacionLapsoCriterio.INDICADOR_CHOICES

    alumno = models.ForeignKey(Alumnos, on_delete=models.CASCADE, db_column='id_alumno')
    periodo = models.ForeignKey(PeriodoCalificacion, on_delete=models.CASCADE, db_column='id_periodo')
    criterio = models.ForeignKey(
        CriterioEvaluacion,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        db_column='id_criterio',
    )
    texto = models.TextField(blank=True, default='', db_column='texto')
    sugerencias = models.TextField(blank=True, null=True, db_column='sugerencias')
    indicador = models.CharField(
        max_length=2,
        choices=INDICADOR_CHOICES,
        blank=True,
        default='',
        db_column='indicador',
    )
    orden = models.PositiveIntegerField(default=0, db_column='orden')

    class Meta:
        db_table = 'aprendizaje_alcanzado'
        unique_together = ('alumno', 'periodo', 'orden')
        verbose_name = 'Aprendizaje Alcanzado'
        verbose_name_plural = 'Aprendizajes Alcanzados'

    def __str__(self):
        return f"Aprendizajes de {self.alumno} - {self.periodo}"


class ConstanciaProsecucionFinal(models.Model):
    """
    Boleta oficial única de Julio emitida por administración.
    Una constancia por alumno y periodo escolar.
    """

    alumno = models.ForeignKey(
        Alumnos,
        on_delete=models.CASCADE,
        db_column='id_alumno',
        db_constraint=False,
        help_text='FK hacia la tabla legacy alumnos (id_alumno es INT en ambos lados).',
    )
    periodo_escolar = models.CharField(
        max_length=9,
        db_column='periodo_escolar',
        help_text='Ej: "2025-2026".',
    )
    literal_final = models.CharField(
        max_length=1,
        db_column='literal_final',
        blank=True,
        null=True,
        validators=[
            RegexValidator(
                regex=r'^[A-E]$',
                message='El literal final debe ser una letra de la A a la E (mayúscula).',
            ),
        ],
        help_text='Letra final A-E.',
    )
    grado_cursado = models.CharField(
        max_length=50,
        db_column='grado_cursado',
        blank=True,
        null=True,
        help_text='Grado cursado (ej. "Primer", "Segundo", ..., "Quinto").',
    )
    lugar_expedicion = models.CharField(
        max_length=100,
        db_column='lugar_expedicion',
        blank=True,
        null=True,
        help_text='Lugar de expedición de la constancia (ej. "Calabozo").',
    )
    promovido_al_grado = models.CharField(
        max_length=50,
        db_column='promovido_al_grado',
        blank=True,
        null=True,
        help_text='Ej: "Tercer Grado".',
    )
    fecha_expedicion = models.DateField(
        db_column='fecha_expedicion',
        blank=True,
        null=True,
        help_text='Fecha de expedición de la constancia (YYYY-MM-DD).',
    )

    class Meta:
        db_table = 'constancia_prosecucion_final'
        verbose_name = 'Constancia de Prosecución Final'
        verbose_name_plural = 'Constancias de Prosecución Final'
        unique_together = ('alumno', 'periodo_escolar')

    def __str__(self):
        return f"Constancia {self.alumno} - {self.periodo_escolar} ({self.literal_final})"


class ConfiguracionAsistenciaPublica(models.Model):
    """
    Configuración para el enlace público de toma de asistencia diaria.
    Se crea de lunes a viernes con vigencia de 24 horas (7:00 AM a 7:00 AM del día siguiente).
    No se permiten fechas repetidas.
    """

    id_config = models.AutoField(primary_key=True, db_column='id_config')
    activo = models.BooleanField(default=False, db_column='activo')
    token_acceso = models.CharField(max_length=255, unique=True, db_column='token_acceso', blank=True)
    fecha_dia = models.DateField(db_column='fecha_dia')
    fecha_vigencia_inicio = models.DateTimeField(db_column='fecha_vigencia_inicio', blank=True)
    fecha_vigencia_fin = models.DateTimeField(db_column='fecha_vigencia_fin', blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True, db_column='fecha_creacion')
    institucion = models.ForeignKey(
        'core.Institucion',
        on_delete=models.CASCADE,
        db_column='id_institucion',
        null=True,
        blank=True,
        default=1,
    )

    class Meta:
        managed = True
        db_table = 'configuracion_asistencia_publica'
        verbose_name = 'Configuración Asistencia Pública'
        verbose_name_plural = 'Configuración Asistencia Pública'
        ordering = ['-fecha_dia']
        unique_together = (('institucion', 'fecha_dia'),)

    def clean(self):
        """Validaciones de negocio.
        - Sólo se permite crear configuraciones de lunes a viernes.
        - La vigencia siempre es de 24 horas comenzando a las 07:00 del día indicado.
        """
        from datetime import datetime, time, timedelta
        from django.conf import settings
        from django.utils import timezone

        if not self.fecha_dia:
            self.fecha_dia = timezone.localdate()

        # Validar día de la semana (0 = lunes, 4 = viernes)
        if self.fecha_dia.weekday() > 4:
            raise ValidationError('La configuración solo puede crearse de lunes a viernes.')

        # Calcular inicio y fin de vigencia (respetando USE_TZ para SQLite en tests)
        inicio = datetime.combine(self.fecha_dia, time(hour=7, minute=0))
        if settings.USE_TZ and timezone.is_naive(inicio):
            inicio = timezone.make_aware(inicio)
        fin = inicio + timedelta(hours=24)
        self.fecha_vigencia_inicio = inicio
        self.fecha_vigencia_fin = fin

    def save(self, *args, **kwargs):
        if not self.token_acceso:
            self.token_acceso = secrets.token_urlsafe(32)
        if not self.fecha_dia:
            from django.utils import timezone
            self.fecha_dia = timezone.localdate()
        self.full_clean()
        super().save(*args, **kwargs)

    def esta_vigente(self, ahora=None):
        ahora = ahora or timezone.now()
        return bool(
            self.activo
            and self.fecha_vigencia_inicio
            and self.fecha_vigencia_fin
            and self.fecha_vigencia_inicio <= ahora < self.fecha_vigencia_fin
        )

    def __str__(self):
        return f'Asistencia Pública - {self.fecha_dia} - {"Activa" if self.activo else "Inactiva"}'


class ConfiguracionInstitucional(models.Model):
    """
    Datos institucionales y de dirección para la generación de
    Constancias de Prosecución en el Nivel de Educación Primaria.
    Solo debe existir un registro (singleton) en la base de datos.
    """

    id_configuracion = models.AutoField(primary_key=True, db_column='id_configuracion')

    nombre_institucion = models.CharField(
        max_length=200,
        db_column='nombre_institucion',
        blank=True,
        null=True,
        help_text='Nombre oficial de la Institución Educativa.',
    )
    municipio = models.CharField(
        max_length=100,
        db_column='municipio',
        blank=True,
        null=True,
        help_text='Municipio donde está ubicada la institución.',
    )
    parroquia = models.CharField(
        max_length=100,
        db_column='parroquia',
        blank=True,
        null=True,
        help_text='Parroquia donde está ubicada la institución.',
    )
    cdce_estadal = models.CharField(
        max_length=200,
        db_column='cdce_estadal',
        blank=True,
        null=True,
        help_text='Centro de Desarrollo de la Calidad Educativa Estadal.',
    )

    director_institucion_nombre = models.CharField(
        max_length=200,
        db_column='director_institucion_nombre',
        blank=True,
        null=True,
        help_text='Nombre completo del Director(a) de la Institución Educativa.',
    )
    director_institucion_cedula = models.CharField(
        max_length=20,
        db_column='director_institucion_cedula',
        blank=True,
        null=True,
        help_text='Cédula de Identidad del Director(a) de la Institución (ej. V-12345678).',
    )

    director_cdce_nombre = models.CharField(
        max_length=200,
        db_column='director_cdce_nombre',
        blank=True,
        null=True,
        help_text='Nombre completo del Director(a) del CDCE Estadal.',
    )
    director_cdce_cedula = models.CharField(
        max_length=20,
        db_column='director_cdce_cedula',
        blank=True,
        null=True,
        help_text='Cédula de Identidad del Director(a) del CDCE Estadal (ej. V-12345678).',
    )

    fecha_actualizacion = models.DateTimeField(
        auto_now=True,
        db_column='fecha_actualizacion',
    )

    class Meta:
        managed = True
        db_table = 'configuracion_institucional'
        verbose_name = 'Configuración Institucional'
        verbose_name_plural = 'Configuración Institucional'

    def save(self, *args, **kwargs):
        # Singleton: asegurar que solo exista un registro
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        # Evitar eliminar el registro singleton
        pass

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return f'Configuración Institucional - {self.nombre_institucion}'


class Materia(models.Model):
    """Asignatura del plan de estudios (Media General: 7mo a 2do Diversificado)."""

    id_materia = models.AutoField(primary_key=True)
    institucion = models.ForeignKey(
        'core.Institucion',
        on_delete=models.CASCADE,
        db_column='id_institucion',
        default=1,
    )
    grado = models.ForeignKey(
        'core.GradosAcademicos',
        on_delete=models.SET_NULL,
        db_column='id_grado',
        null=True,
        blank=True,
        db_constraint=False,
    )
    nombre = models.CharField(max_length=120)
    codigo = models.CharField(max_length=20, blank=True, null=True)
    orden = models.PositiveSmallIntegerField(default=1)
    activa = models.BooleanField(default=True)

    class Meta:
        managed = True
        db_table = 'materias'
        unique_together = (('institucion', 'grado', 'nombre'),)
        ordering = ['orden', 'nombre']

    def __str__(self):
        return self.nombre


class CalificacionNumerica(models.Model):
    """Calificación numérica (1–20) por alumno, grupo, materia y lapso."""

    LAPSO_CHOICES = [
        (1, '1er Lapso'),
        (2, '2do Lapso'),
        (3, '3er Lapso'),
    ]

    id_calificacion = models.AutoField(primary_key=True)
    institucion = models.ForeignKey(
        'core.Institucion',
        on_delete=models.CASCADE,
        db_column='id_institucion',
        default=1,
    )
    alumno = models.ForeignKey(
        Alumnos,
        on_delete=models.CASCADE,
        db_column='id_alumno',
        db_constraint=False,
    )
    grupo = models.ForeignKey(
        GruposAcademicos,
        on_delete=models.CASCADE,
        db_column='id_grupo',
        db_constraint=False,
    )
    materia = models.ForeignKey(
        Materia,
        on_delete=models.CASCADE,
        db_column='id_materia',
    )
    lapso = models.PositiveSmallIntegerField(choices=LAPSO_CHOICES)
    nota = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        validators=[MinValueValidator(1), MaxValueValidator(20)],
    )
    observaciones = models.CharField(max_length=255, blank=True, null=True)
    fecha_registro = models.DateTimeField(auto_now=True)

    class Meta:
        managed = True
        db_table = 'calificaciones_numericas'
        unique_together = (('alumno', 'grupo', 'materia', 'lapso'),)
        ordering = ['materia__orden', 'lapso']

    def __str__(self):
        return f'{self.alumno_id} - {self.materia_id} (L{self.lapso}): {self.nota}'

