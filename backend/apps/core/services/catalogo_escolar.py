"""
Servicio centralizado de estructura educativa (SRP).

Responsabilidad única: garantizar de forma idempotente la existencia de los
catálogos educativos base (niveles, secciones y grados académicos) para una
institución dada, sin duplicar registros ya existentes.

Diseño Abierto/Cerrado: la lista de niveles, secciones y grados se declara en
estructuras de datos; para extender el catálogo (p. ej. 3er Diversificado o
sección 'I') basta con editar estas listas, sin tocar la lógica de creación.
"""

from apps.core.models import GradosAcademicos, NivelesEducativos, Secciones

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


def asegurar_catalogos_base(institucion_id=1):
    """Crea niveles, secciones y grados base para la institución si no existen.

    Returns:
        dict con claves 'niveles', 'secciones' y 'grados' conteniendo las
        instancias creadas o ya existentes.
    """
    # Niveles educativos (catálogo global, sin institución)
    niveles_creados = {}
    for nombre_nivel in NIVELES_BASE:
        nivel, _ = NivelesEducativos.objects.get_or_create(nombre_nivel=nombre_nivel)
        niveles_creados[nombre_nivel] = nivel

    # Secciones (catálogo global, sin institución en el modelo legacy actual)
    secciones_creadas = []
    for nombre_seccion in SECCIONES_BASE:
        seccion, _ = Secciones.objects.get_or_create(nombre_seccion=nombre_seccion)
        secciones_creadas.append(seccion)

    # Grados académicos vinculados a la institución solicitada
    grados_creados = []
    for nombre_nivel, grados in GRADOS_POR_NIVEL.items():
        nivel = niveles_creados[nombre_nivel]
        for nombre_grado, orden in grados:
            grado, _ = GradosAcademicos.objects.get_or_create(
                id_nivel=nivel,
                nombre_grado=nombre_grado,
                institucion_id=institucion_id,
                defaults={'orden': orden},
            )
            grados_creados.append(grado)

    return {
        'niveles': list(niveles_creados.values()),
        'secciones': secciones_creadas,
        'grados': grados_creados,
    }
