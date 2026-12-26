"""Servicios de ciclo de vida de instituciones."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from apps.academico.models import (
    Alumnos,
    Asistencias,
    Calificaciones,
    GruposAcademicos,
    Inscripciones,
)
from apps.core.models import (
    GradosAcademicos,
    PeriodosAcademicos,
    Usuarios,
)
from apps.personal.models import Profesores


@transaction.atomic
def eliminar_institucion_completa(institucion):
    """Elimina una institución secundaria y sus datos legacy asociados."""
    if institucion.id_institucion == 1:
        raise ValidationError(
            'No se puede eliminar la institución principal del sistema.'
        )

    institucion_id = institucion.id_institucion

    Calificaciones.objects.filter(
        Q(inscripcion__alumno__institucion_id=institucion_id)
        | Q(inscripcion__grupo__institucion_id=institucion_id)
    ).delete()
    Asistencias.objects.filter(
        Q(alumno__institucion_id=institucion_id)
        | Q(grupo__institucion_id=institucion_id)
    ).delete()
    Inscripciones.objects.filter(
        Q(alumno__institucion_id=institucion_id)
        | Q(grupo__institucion_id=institucion_id)
    ).delete()
    Alumnos.objects.filter(institucion_id=institucion_id).delete()
    GruposAcademicos.objects.filter(institucion_id=institucion_id).delete()
    Profesores.objects.filter(institucion_id=institucion_id).delete()
    GradosAcademicos.objects.filter(institucion_id=institucion_id).delete()
    PeriodosAcademicos.objects.filter(institucion_id=institucion_id).delete()
    Usuarios.objects.filter(institucion_id=institucion_id).delete()

    institucion.delete()
