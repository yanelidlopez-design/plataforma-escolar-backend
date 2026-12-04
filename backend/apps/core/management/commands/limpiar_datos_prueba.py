from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.academico.models import (
    Alumnos,
    AprendizajeAlcanzado,
    Asistencias,
    Calificaciones,
    ConfiguracionAsistenciaPublica,
    ConstanciaProsecucionFinal,
    CriterioEvaluacion,
    CriterioPeriodo,
    EvaluacionLapsoCriterio,
    GruposAcademicos,
    Inscripciones,
    PeriodoCalificacion,
    PeriodoInscripcion,
    Reporte,
)
from apps.academico.models import ConfiguracionInstitucional
from apps.core.models import (
    BuzonSoporte,
    CalificacionPublicaEnlace,
    ConfiguracionPlantel,
    Direcciones,
    GradosAcademicos,
    NivelesEducativos,
    PeriodosAcademicos,
    Secciones,
    Turnos,
    Usuarios,
)
from apps.personal.models import (
    AlumnoRepresentante,
    HijosPersonal,
    Profesores,
    RegistroPublicoPersonal,
    RepresentantesLegales,
)


DATOS_OPERATIVOS = (
    ('Reportes', Reporte, None),
    ('Evaluaciones cualitativas', EvaluacionLapsoCriterio, None),
    ('Aprendizajes alcanzados', AprendizajeAlcanzado, None),
    ('Constancias de prosecución', ConstanciaProsecucionFinal, None),
    ('Relaciones criterio-lapso', CriterioPeriodo, None),
    ('Calificaciones', Calificaciones, None),
    ('Asistencias', Asistencias, None),
    ('Inscripciones', Inscripciones, None),
    ('Relaciones alumno-representante', AlumnoRepresentante, None),
    ('Hijos de personal', HijosPersonal, None),
    ('Criterios de evaluación', CriterioEvaluacion, None),
    ('Grupos académicos', GruposAcademicos, None),
    ('Periodos de calificación', PeriodoCalificacion, None),
    ('Periodos de inscripción externa', PeriodoInscripcion, None),
    ('Enlaces de asistencia pública', ConfiguracionAsistenciaPublica, None),
    ('Enlaces de registro de personal', RegistroPublicoPersonal, None),
    ('Enlaces de calificación pública', CalificacionPublicaEnlace, None),
    ('Tickets del buzón de soporte', BuzonSoporte, None),
    ('Alumnos', Alumnos, None),
    ('Representantes legales', RepresentantesLegales, None),
    ('Personal', Profesores, None),
    ('Direcciones', Direcciones, None),
    ('Usuarios no administradores', Usuarios, lambda queryset: queryset.exclude(rol='admin')),
)

CATALOGOS_PRESERVADOS = (
    PeriodosAcademicos,
    NivelesEducativos,
    GradosAcademicos,
    Secciones,
    Turnos,
)

CONFIGURACIONES_PRESERVADAS = (
    ConfiguracionInstitucional,
    ConfiguracionPlantel,
)


class Command(BaseCommand):
    help = 'Elimina todos los datos operativos de preproducción y conserva configuración y catálogos.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--confirmar',
            action='store_true',
            help='Confirma que esta base contiene únicamente datos operativos descartables.',
        )

    def handle(self, *args, **options):
        if not options['confirmar']:
            self.stderr.write(self.style.WARNING(
                'ADVERTENCIA: no se eliminó ningún dato. En preproducción, reintente con --confirmar.'
            ))
            raise CommandError(
                'Se requiere --confirmar para limpiar los registros operativos.'
            )

        archivos_reportes = list(
            Reporte.objects.exclude(archivo='').values_list('archivo', flat=True)
        )
        with transaction.atomic():
            administrador = Usuarios.objects.select_for_update().filter(
                nombre_usuario='admin1',
                rol='admin',
            ).first()
            if administrador is None:
                raise CommandError(
                    'Se abortó la limpieza: no existe el usuario administrador admin1.'
                )
            if not ConfiguracionInstitucional.objects.exists():
                raise CommandError(
                    'Se abortó la limpieza: no existe ConfiguracionInstitucional para preservar.'
                )

            admin_snapshot = self._snapshot(Usuarios.objects.filter(pk=administrador.pk))
            configuracion_snapshot = {
                modelo: self._snapshot(modelo.objects.all())
                for modelo in CONFIGURACIONES_PRESERVADAS
            }
            catalogos_snapshot = {
                modelo: self._snapshot(modelo.objects.all())
                for modelo in CATALOGOS_PRESERVADOS
            }
            conteos_iniciales = {
                nombre: self._queryset(modelo, filtro).count()
                for nombre, modelo, filtro in DATOS_OPERATIVOS
            }

            for _nombre, modelo, filtro in DATOS_OPERATIVOS:
                self._queryset(modelo, filtro).delete()

            administrador_actual = Usuarios.objects.filter(
                pk=administrador.pk,
                nombre_usuario='admin1',
                rol='admin',
            )
            if self._snapshot(administrador_actual) != admin_snapshot:
                raise CommandError('La cuenta admin1 cambió durante la limpieza; se revirtió la operación.')

            for modelo, snapshot in configuracion_snapshot.items():
                if self._snapshot(modelo.objects.all()) != snapshot:
                    raise CommandError(
                        f'{modelo.__name__} cambió durante la limpieza; se revirtió la operación.'
                    )

            for modelo, snapshot in catalogos_snapshot.items():
                if self._snapshot(modelo.objects.all()) != snapshot:
                    raise CommandError(
                        f'El catálogo {modelo.__name__} cambió durante la limpieza; se revirtió la operación.'
                    )

            pendientes = [
                nombre
                for nombre, modelo, filtro in DATOS_OPERATIVOS
                if self._queryset(modelo, filtro).exists()
            ]
            if pendientes:
                raise CommandError(
                    'La limpieza dejó registros operativos; se revirtió la operación: '
                    + ', '.join(pendientes)
                )

        almacenamiento_reportes = Reporte._meta.get_field('archivo').storage
        for archivo in archivos_reportes:
            almacenamiento_reportes.delete(archivo)

        self.stdout.write('Resumen de registros eliminados:')
        for nombre, _, _ in DATOS_OPERATIVOS:
            self.stdout.write(f'  {nombre}: {conteos_iniciales[nombre]}')
        self.stdout.write(
            self.style.SUCCESS(
                'Verificación correcta: admin1, ConfiguracionInstitucional, '
                'ConfiguracionPlantel y catálogos estructurales permanecen intactos.'
            )
        )

    @staticmethod
    def _queryset(modelo, filtro):
        queryset = modelo.objects.all()
        return filtro(queryset) if filtro else queryset

    @staticmethod
    def _snapshot(queryset):
        primary_key = queryset.model._meta.pk.name
        return list(queryset.order_by(primary_key).values())
