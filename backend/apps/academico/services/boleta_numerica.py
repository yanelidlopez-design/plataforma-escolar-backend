"""
Servicio de Boleta Consolidada y Redondeo Oficial para Media General (SRP).

Calcula definitivas numéricas (escala 1–20) usando `Decimal` con redondeo
estándar hacia arriba a partir de .5 (`ROUND_HALF_UP`) y consolida todas las
materias de un alumno en una sola estructura de boleta.
"""

from decimal import Decimal, ROUND_HALF_UP
from django.db.models import Q

from apps.academico.models import Alumnos, CalificacionNumerica, GruposAcademicos, Materia


def _a_decimal(valor):
    if valor is None:
        return None
    return Decimal(str(valor))


def calcular_definitiva_materia(nota_l1, nota_l2, nota_l3):
    """Calcula promedio exacto y definitiva redondeada (ROUND_HALF_UP) para una materia."""
    notas = [n for n in (_a_decimal(nota_l1), _a_decimal(nota_l2), _a_decimal(nota_l3)) if n is not None]
    if not notas:
        return {
            'promedio_exacto': None,
            'definitiva_redondeada': None,
            'aprobado': False,
        }

    promedio_exacto = (sum(notas) / Decimal(len(notas))).quantize(
        Decimal('0.01'),
        rounding=ROUND_HALF_UP,
    )
    definitiva_redondeada = int(
        promedio_exacto.quantize(Decimal('1'), rounding=ROUND_HALF_UP)
    )
    return {
        'promedio_exacto': float(promedio_exacto),
        'definitiva_redondeada': definitiva_redondeada,
        'aprobado': definitiva_redondeada >= 10,
    }


def construir_boleta_consolidada(alumno_id, grupo_id, institucion_id):
    """Construye la boleta numérica consolidada con todas las materias activas."""
    inst_id = institucion_id or 1
    alumno = Alumnos.objects.filter(pk=alumno_id, institucion_id=inst_id).first()
    if alumno is None:
        return None

    grupo = (
        GruposAcademicos.objects
        .select_related('grado', 'seccion', 'turno', 'nivel', 'periodo')
        .filter(pk=grupo_id, periodo__institucion_id=inst_id)
        .first()
    )
    if grupo is None:
        return None

    materias = list(
        Materia.objects
        .filter(institucion_id=inst_id, activa=True)
        .filter(Q(grado_id=grupo.grado_id) | Q(grado__isnull=True))
        .order_by('orden', 'nombre')
    )

    calificaciones = CalificacionNumerica.objects.filter(
        institucion_id=inst_id,
        alumno_id=alumno_id,
        grupo_id=grupo_id,
    )
    notas_por_materia = {}
    for calif in calificaciones:
        notas_por_materia.setdefault(calif.materia_id, {})[calif.lapso] = float(calif.nota)

    filas_materias = []
    definitivas_validas = []
    for materia in materias:
        lapsos = notas_por_materia.get(materia.id_materia, {})
        l1 = lapsos.get(1)
        l2 = lapsos.get(2)
        l3 = lapsos.get(3)
        resumen = calcular_definitiva_materia(l1, l2, l3)
        if resumen['definitiva_redondeada'] is not None:
            definitivas_validas.append(Decimal(str(resumen['definitiva_redondeada'])))

        filas_materias.append({
            'id_materia': materia.id_materia,
            'nombre': materia.nombre,
            'codigo': materia.codigo,
            'orden': materia.orden,
            'lapso_1': l1,
            'lapso_2': l2,
            'lapso_3': l3,
            'promedio_exacto': resumen['promedio_exacto'],
            'definitiva_redondeada': resumen['definitiva_redondeada'],
            'aprobado': resumen['aprobado'],
        })

    promedio_general = None
    if definitivas_validas:
        promedio_general = float(
            (sum(definitivas_validas) / Decimal(len(definitivas_validas))).quantize(
                Decimal('0.01'),
                rounding=ROUND_HALF_UP,
            )
        )

    return {
        'alumno': {
            'id_alumno': alumno.id_alumno,
            'nombre_completo': ' '.join(filter(None, [
                alumno.primer_nombre,
                alumno.segundo_nombre,
                alumno.primer_apellido,
                alumno.segundo_apellido,
            ])),
            'cedula_escolar': alumno.cedula_escolar,
            'numero_documento_identidad': alumno.numero_documento_identidad,
        },
        'grupo': {
            'id_grupo': grupo.id_grupo,
            'grado': grupo.grado.nombre_grado if grupo.grado_id else None,
            'seccion': grupo.seccion.nombre_seccion if grupo.seccion_id else None,
            'nivel': grupo.nivel.nombre_nivel if grupo.nivel_id else None,
            'periodo': grupo.periodo.nombre_periodo if grupo.periodo_id else None,
        },
        'materias': filas_materias,
        'promedio_general': promedio_general,
    }
