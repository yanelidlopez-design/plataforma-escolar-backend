"""
Servicio centralizado de estructura educativa (SRP).

Responsabilidad única: garantizar de forma idempotente la existencia de los
catálogos educativos base (niveles, secciones y grados académicos) para una
institución dada, sin duplicar registros ya existentes.

Diseño Abierto/Cerrado: la lista de niveles, secciones y grados se declara en
estructuras de datos; para extender el catálogo (p. ej. 3er Diversificado o
sección 'I') basta con editar estas listas, sin tocar la lógica de creación.
"""

import re
from datetime import date

from apps.academico.models import GruposAcademicos, Materia
from apps.core.models import (
    GradosAcademicos,
    NivelesEducativos,
    PeriodosAcademicos,
    Secciones,
    Turnos,
)

NIVELES_BASE = ['Preescolar', 'Primaria', 'Media General']

SECCIONES_BASE = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H']

# (nombre_grado, orden) por nivel. El orden es global y secuencial.
GRADOS_POR_NIVEL = {
    'Preescolar': [
        ('Inicial 1', 1),
        ('Inicial 2', 2),
        ('Inicial 3', 3),
    ],
    'Primaria': [
        ('1er Grado', 4),
        ('2do Grado', 5),
        ('3er Grado', 6),
        ('4to Grado', 7),
        ('5to Grado', 8),
        ('6to Grado', 9),
    ],
    'Media General': [
        ('7mo Grado (1er Año)', 10),
        ('8vo Grado (2do Año)', 11),
        ('9no Grado (3er Año)', 12),
        ('1ro Diversificado (4to Año)', 13),
        ('2do Diversificado (5to Año)', 14),
    ],
}

MATERIAS_MEDIA_GENERAL = [
    ('Castellano', 1),
    ('Inglés y otras Lenguas Extranjeras', 2),
    ('Matemática', 3),
    ('Educación Física', 4),
    ('Arte y Patrimonio', 5),
    ('Ciencias Naturales', 6),
    ('Física', 7),
    ('Química', 8),
    ('Biología', 9),
    ('Geografía, Historia y Ciudadanía', 10),
    ('Formación para la Soberanía Nacional', 11),
    ('Orientación y Convivencia', 12),
]


def asegurar_catalogos_base(
    institucion_id=1,
    niveles=None,
    secciones=None,
    periodo_nombre=None,
):
    """Crea niveles, secciones y grados base para la institución si no existen.

    Returns:
        dict con claves 'niveles', 'secciones' y 'grados' conteniendo las
        instancias creadas o ya existentes.
    """
    niveles_habilitados = list(NIVELES_BASE if niveles is None else niveles)
    secciones_habilitadas = list(SECCIONES_BASE if secciones is None else secciones)
    periodo_nombre = periodo_nombre or '2026-2027'

    niveles_habilitados = [nivel for nivel in niveles_habilitados if nivel in GRADOS_POR_NIVEL]
    secciones_habilitadas = [str(seccion).strip().upper() for seccion in secciones_habilitadas if str(seccion).strip()]

    # Niveles educativos (catálogo global, sin institución)
    niveles_creados = {}
    for nombre_nivel in niveles_habilitados:
        nivel, _ = NivelesEducativos.objects.get_or_create(nombre_nivel=nombre_nivel)
        niveles_creados[nombre_nivel] = nivel

    # Secciones (catálogo global, sin institución en el modelo legacy actual)
    secciones_creadas = []
    for nombre_seccion in dict.fromkeys(secciones_habilitadas):
        seccion, _ = Secciones.objects.get_or_create(nombre_seccion=nombre_seccion)
        secciones_creadas.append(seccion)

    # Grados académicos vinculados a la institución solicitada
    grados_creados = []
    for nombre_nivel in niveles_habilitados:
        grados = GRADOS_POR_NIVEL[nombre_nivel]
        nivel = niveles_creados[nombre_nivel]
        for nombre_grado, orden in grados:
            grado, _ = GradosAcademicos.objects.get_or_create(
                id_nivel=nivel,
                nombre_grado=nombre_grado,
                institucion_id=institucion_id,
                defaults={'orden': orden},
            )
            grados_creados.append(grado)

    # Materias base de Media General (grado=None, globales para secundaria del plantel)
    materias_creadas = []
    for nombre_materia, orden in MATERIAS_MEDIA_GENERAL:
        materia, _ = Materia.objects.get_or_create(
            institucion_id=institucion_id,
            grado=None,
            nombre=nombre_materia,
            defaults={'orden': orden, 'activa': True},
        )
        materias_creadas.append(materia)

    años = re.findall(r'\d{4}', periodo_nombre)
    if len(años) >= 2:
        fecha_inicio = date(int(años[0]), 9, 1)
        fecha_fin = date(int(años[1]), 8, 31)
    elif len(años) == 1:
        fecha_inicio = date(int(años[0]), 9, 1)
        fecha_fin = date(int(años[0]) + 1, 8, 31)
    else:
        fecha_inicio = date(2026, 9, 1)
        fecha_fin = date(2027, 8, 31)

    codigo_periodo = periodo_nombre if institucion_id == 1 else f'{periodo_nombre}-{institucion_id}'
    PeriodosAcademicos.objects.filter(institucion_id=institucion_id).update(activo=False)
    periodo, _ = PeriodosAcademicos.objects.get_or_create(
        codigo_periodo=codigo_periodo,
        defaults={
            'nombre_periodo': periodo_nombre,
            'fecha_inicio': fecha_inicio,
            'fecha_fin': fecha_fin,
            'activo': True,
            'institucion_id': institucion_id,
        },
    )
    if periodo.institucion_id != institucion_id:
        periodo.institucion_id = institucion_id
    periodo.nombre_periodo = periodo_nombre
    periodo.fecha_inicio = fecha_inicio
    periodo.fecha_fin = fecha_fin
    periodo.activo = True
    periodo.save()

    turno, _ = Turnos.objects.get_or_create(nombre_turno='Mañana')
    grupos_creados = []
    for grado in grados_creados:
        nivel = grado.id_nivel
        for seccion in secciones_creadas:
            grupo, _ = GruposAcademicos.objects.get_or_create(
                periodo=periodo,
                grado=grado,
                seccion=seccion,
                turno=turno,
                institucion_id=institucion_id,
                defaults={'nivel': nivel, 'cupo_maximo': 30},
            )
            grupos_creados.append(grupo)

    return {
        'niveles': list(niveles_creados.values()),
        'secciones': secciones_creadas,
        'grados': grados_creados,
        'materias': materias_creadas,
        'periodo': periodo,
        'grupos': grupos_creados,
    }
