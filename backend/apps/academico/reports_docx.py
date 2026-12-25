"""
Generador oficial de Constancia de Prosecución en el Nivel de Educación Primaria
en formato Word (.docx), según especificaciones y estructura del Ministerio
del Poder Popular para la Educación (Venezuela).

IMPORTANTE: Si el usuario dispone de los archivos PNG oficiales exactos, puede
reemplazarlos directamente en backend/static/img/:
  - membrete_mppe.png   (logo institucional con bandera de Venezuela)
  - escudo_estado.png   (escudo/emblema del estado)
  - franja_inferior.png (banner tricolor para el pie de página)

El generador los tomará automáticamente si existen; si no, usa los placeholder
generados con Pillow al importar el módulo.
"""
import io
import logging
from datetime import date
from typing import Optional, Tuple
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from django.utils.text import get_valid_filename

import docx
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL, WD_ROW_HEIGHT_RULE
from docx.oxml import parse_xml
from docx.oxml.ns import qn

from .models import (
    Alumnos,
    ConstanciaProsecucionFinal,
    ConfiguracionInstitucional,
)

logger = logging.getLogger(__name__)

MESES = (
    'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
    'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
)

ORDINALES = {
    '1': 'Primer',
    '2': 'Segundo',
    '3': 'Tercer',
    '4': 'Cuarto',
    '5': 'Quinto',
    '6': 'Sexto',
}

# ---------------------------------------------------------------------------
# Rutas de imágenes oficiales (placeholder generado si faltan)
# ---------------------------------------------------------------------------
_STATIC_IMG_DIR = Path(settings.BASE_DIR) / 'backend' / 'static' / 'img'
_MEMBRETE_PATH = _STATIC_IMG_DIR / 'membrete_mppe.png'
_ESCUDO_PATH = _STATIC_IMG_DIR / 'escudo_estado.png'
_ESCUDO_PLANTEL_PATH = _STATIC_IMG_DIR / 'escudo_plantel.png'
_FRANJA_PATH = _STATIC_IMG_DIR / 'franja_inferior.png'


def _garantizar_imagenes_placeholder():
    """
    Crea imágenes placeholder con Pillow si aún no existen en backend/static/img/.
    Esto permite que el documento se genere inmediatamente aunque el usuario
    no haya subido los PNG oficiales. Cuando los reemplace, se usarán automáticamente.
    """
    _STATIC_IMG_DIR.mkdir(parents=True, exist_ok=True)

    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        logger.debug('Pillow no disponible; no se generarán placeholders de imagen.')
        return

    AMARILLO = (255, 223, 0)
    AZUL = (0, 55, 153)
    ROJO = (206, 17, 38)
    BLANCO = (255, 255, 255)

    def _fuente(tamano, negrita=False):
        rutas = [
            '/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf' % ('-Bold' if negrita else ''),
            '/usr/share/fonts/truetype/liberation/Liberation%sSans%s.ttf' % ('' if negrita else '', ''),
            '/usr/share/fonts/truetype/freefont/FreeSans%s.ttf' % ('Bold' if negrita else ''),
        ]
        for ruta in rutas:
            try:
                return ImageFont.truetype(ruta, tamano)
            except Exception:
                continue
        return ImageFont.load_default()

    import math

    # 1. membrete_mppe.png
    if not _MEMBRETE_PATH.is_file():
        w, h = 1200, 400
        img = Image.new('RGB', (w, h), BLANCO)
        draw = ImageDraw.Draw(img)
        tercio = h // 3
        draw.rectangle([0, 0, w, tercio], fill=AMARILLO)
        draw.rectangle([0, tercio, w, 2 * tercio], fill=AZUL)
        draw.rectangle([0, 2 * tercio, w, h], fill=ROJO)

        cx, cy = w // 2, tercio + tercio // 2
        radio_arco = 110
        for i in range(8):
            angulo = math.radians(180 - (i * 20))
            sx = int(cx + radio_arco * math.cos(angulo))
            sy = int(cy + radio_arco * math.sin(angulo) * 0.6)
            r_estrella = 14
            draw.ellipse([sx - r_estrella, sy - r_estrella, sx + r_estrella, sy + r_estrella], fill=BLANCO)

        f_titulo = _fuente(40, negrita=True)
        f_sub = _fuente(28)
        texto1 = 'REPÚBLICA BOLIVARIANA DE VENEZUELA'
        texto2 = 'Ministerio del Poder Popular para la EDUCACIÓN'
        y_texto = tercio + 30

        overlay = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        ovd = ImageDraw.Draw(overlay)
        ovd.rectangle([0, y_texto - 15, w, y_texto + 100], fill=(0, 55, 153, 160))
        img = Image.alpha_composite(img.convert('RGBA'), overlay).convert('RGB')
        draw = ImageDraw.Draw(img)

        b1 = draw.textbbox((0, 0), texto1, font=f_titulo)
        b2 = draw.textbbox((0, 0), texto2, font=f_sub)
        w1 = b1[2] - b1[0]
        w2 = b2[2] - b2[0]
        draw.text(((w - w1) // 2, y_texto), texto1, font=f_titulo, fill=BLANCO)
        draw.text(((w - w2) // 2, y_texto + 55), texto2, font=f_sub, fill=BLANCO)
        img.save(_MEMBRETE_PATH, dpi=(300, 300))

    # 2. escudo_estado.png
    if not _ESCUDO_PATH.is_file():
        w2, h2 = 400, 400
        escudo = Image.new('RGB', (w2, h2), BLANCO)
        d = ImageDraw.Draw(escudo)
        d.ellipse([20, 20, w2 - 20, h2 - 20], outline=AZUL, width=8)
        d.ellipse([45, 45, w2 - 45, h2 - 45], outline=AMARILLO, width=4)
        f = _fuente(24, negrita=True)
        txt = 'ESCUDO\nESTADAL'
        bbox = d.textbbox((0, 0), txt, font=f)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        d.text(((w2 - tw) // 2, (h2 - th) // 2), txt, font=f, fill=AZUL, align='center')
        escudo.save(_ESCUDO_PATH, dpi=(300, 300))

    # 3. franja_inferior.png
    if not _FRANJA_PATH.is_file():
        w3, h3 = 1200, 180
        franja = Image.new('RGB', (w3, h3), BLANCO)
        df = ImageDraw.Draw(franja)
        tercio3 = h3 // 3
        df.rectangle([0, 0, w3, tercio3], fill=AMARILLO)
        df.rectangle([0, tercio3, w3, 2 * tercio3], fill=AZUL)
        df.rectangle([0, 2 * tercio3, w3, h3], fill=ROJO)

        cy3 = tercio3 + tercio3 // 2
        radio3 = 60
        for i in range(8):
            angulo = math.radians(180 - (i * 20))
            sx = int(w3 // 2 + radio3 * math.cos(angulo))
            sy = int(cy3 + radio3 * math.sin(angulo) * 0.6)
            r3 = 10
            df.ellipse([sx - r3, sy - r3, sx + r3, sy + r3], fill=BLANCO)
        franja.save(_FRANJA_PATH, dpi=(300, 300))


# Generar placeholders al importar el módulo (una sola vez)
_garantizar_imagenes_placeholder()


def _frase_grado(texto: Optional[str]) -> str:
    """Normaliza el nombre del grado a formato 'Primer', 'Segundo', etc."""
    if not texto:
        return '__________'
    t = str(texto).strip()
    partes = t.split()
    primero = partes[0] if partes else ''
    if primero in ORDINALES:
        return ORDINALES[primero]
    limpio = primero.replace('°', '').replace('º', '')
    if limpio in ORDINALES:
        return ORDINALES[limpio]
    for digito, palabra in ORDINALES.items():
        if palabra.lower() in t.lower():
            return palabra
    return t


def _titulo_case(texto: Optional[str]) -> str:
    """Aplica .title() a nombres de personas, instituciones, municipios,
    parroquias y estados. Devuelve '__________' si está vacío."""
    if not texto:
        return '_______________________'
    return str(texto).strip().title()


def _datos_institucionales(institucion=None, institucion_id=None):
    """Recupera la configuración institucional desde Institucion (con fallback a pk=1
    y ConfiguracionInstitucional) y normalización .title().

    Si no hay registro en BD, usa los datos oficiales del plantel como fallback:
    E.B. Creación San José, Calabozo - El Calvario, Cod. DEA OD12431208.
    """
    from apps.core.models import Institucion

    # Datos oficiales de fallback del plantel (según especificaciones del Informe Descriptivo)
    FALLBACK = {
        'nombre_institucion': 'E.B Creación San José',
        'municipio': 'Calabozo',
        'parroquia': 'El Calvario',
        'cdce_estadal': 'CDCE Estadal Calabozo',
        'direccion': 'Urb. San José Obrero, Sector I Calle 1 Manzana A-12',
        'correo': 'Uensanjose4@Gmail.Com',
        'cod_dea': 'OD12431208',
        'logo': None,
        'director_institucion_nombre': '_______________________',
        'director_institucion_cedula': '__________',
        'director_cargo': 'Directora',
        'director_cdce_nombre': '_______________________',
        'director_cdce_cedula': '__________',
    }

    if institucion is None:
        target_id = institucion_id or 1
        try:
            institucion = Institucion.objects.filter(pk=target_id).first()
            if institucion is None and target_id != 1:
                institucion = Institucion.objects.filter(pk=1).first()
        except Exception:
            logger.debug('Error obteniendo Institucion', exc_info=True)
            institucion = None

    try:
        config = ConfiguracionInstitucional.get_solo()
    except Exception:
        logger.debug('Error obteniendo ConfiguracionInstitucional', exc_info=True)
        config = None

    if institucion is not None or config is not None:
        def _campo_o_fallback(inst_val, cfg_val, clave_fallback):
            valor = inst_val or cfg_val
            resultado = _titulo_case(valor) if valor else ''
            if not resultado or resultado == '_______________________':
                return FALLBACK[clave_fallback]
            return resultado

        return {
            'nombre_institucion': _campo_o_fallback(
                getattr(institucion, 'nombre', None),
                getattr(config, 'nombre_institucion', None),
                'nombre_institucion',
            ),
            'municipio': _campo_o_fallback(
                getattr(institucion, 'municipio', None),
                getattr(config, 'municipio', None),
                'municipio',
            ),
            'parroquia': _campo_o_fallback(
                getattr(institucion, 'parroquia', None),
                getattr(config, 'parroquia', None),
                'parroquia',
            ),
            'cdce_estadal': _campo_o_fallback(
                getattr(institucion, 'cdce_estadal', None),
                getattr(config, 'cdce_estadal', None),
                'cdce_estadal',
            ),
            'direccion': getattr(config, 'direccion', None) or FALLBACK['direccion'],
            'correo': getattr(config, 'correo', None) or FALLBACK['correo'],
            'cod_dea': (
                getattr(institucion, 'codigo_dea', None)
                or getattr(config, 'cod_dea', None)
                or FALLBACK['cod_dea']
            ),
            'logo': getattr(config, 'logo', None),
            'director_institucion_nombre': _campo_o_fallback(
                getattr(institucion, 'director_nombre', None),
                getattr(config, 'director_institucion_nombre', None),
                'director_institucion_nombre',
            ),
            'director_institucion_cedula': (
                getattr(institucion, 'director_cedula', None)
                or getattr(config, 'director_institucion_cedula', None)
                or FALLBACK['director_institucion_cedula']
            ).upper(),
            'director_cargo': getattr(config, 'director_cargo', None) or FALLBACK['director_cargo'],
            'director_cdce_nombre': _campo_o_fallback(
                getattr(institucion, 'director_cdce_nombre', None),
                getattr(config, 'director_cdce_nombre', None),
                'director_cdce_nombre',
            ),
            'director_cdce_cedula': (
                getattr(institucion, 'director_cdce_cedula', None)
                or getattr(config, 'director_cdce_cedula', None)
                or FALLBACK['director_cdce_cedula']
            ).upper(),
        }
    return dict(FALLBACK)


def _ruta_escudo_boleta(datos_inst):
    """Usa el logo institucional cargado o el escudo local del plantel."""
    logo = datos_inst.get('logo')
    if logo:
        try:
            ruta_logo = Path(logo.path)
        except (AttributeError, NotImplementedError, OSError, ValueError):
            logger.debug('El logo institucional no tiene una ruta local disponible.')
        else:
            if ruta_logo.is_file():
                return ruta_logo

    if _ESCUDO_PLANTEL_PATH.is_file():
        return _ESCUDO_PLANTEL_PATH
    return _ESCUDO_PATH if _ESCUDO_PATH.is_file() else None


def _configurar_seccion(section):
    """Establece tamaño de página Carta y márgenes de 2.0 cm."""
    section.page_width = Inches(8.5)
    section.page_height = Inches(11.0)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)


def _agregar_membrete_oficial(contenedor):
    """Inserta el membrete y escudo oficiales, con fallback textual seguro."""
    p_logo = contenedor.add_paragraph()
    p_logo.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_logo.paragraph_format.space_before = Pt(0)
    p_logo.paragraph_format.space_after = Pt(0)

    if _MEMBRETE_PATH.is_file():
        try:
            p_logo.add_run().add_picture(str(_MEMBRETE_PATH), width=Inches(2.6))
        except Exception as e:
            logger.debug('No se pudo insertar membrete_mppe.png: %s', e)
            r = p_logo.add_run('REPÚBLICA BOLIVARIANA DE VENEZUELA')
            r.font.name = 'Arial'
            r.font.size = Pt(10)
            r.font.bold = True
    else:
        r = p_logo.add_run('REPÚBLICA BOLIVARIANA DE VENEZUELA')
        r.font.name = 'Arial'
        r.font.size = Pt(10)
        r.font.bold = True

    _agregar_escudo_centrado(contenedor, Inches(1.4))


def _agregar_escudo_centrado(contenedor, ancho, ruta_escudo=None):
    p_escudo = contenedor.add_paragraph()
    p_escudo.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_escudo.paragraph_format.space_before = Pt(0)
    p_escudo.paragraph_format.space_after = Pt(2)

    ruta_escudo = ruta_escudo or _ESCUDO_PATH
    if ruta_escudo.is_file():
        try:
            p_escudo.add_run().add_picture(str(ruta_escudo), width=ancho)
        except Exception as e:
            logger.debug('No se pudo insertar el escudo %s: %s', ruta_escudo, e)


def _agregar_membrete_boleta(contenedor, datos_inst):
    """Agrega las siete líneas institucionales y el escudo de la boleta."""
    municipio = datos_inst.get('municipio') or 'Calabozo'
    parroquia = datos_inst.get('parroquia') or 'El Calvario'
    lineas = (
        'República Bolivariana De Venezuela',
        'Ministerio Del Poder Popular Para La Educación',
        datos_inst.get('nombre_institucion') or 'E.B Creación San José',
        f"Dirección: {datos_inst.get('direccion') or 'Urb. San José Obrero, Sector I Calle 1 Manzana A-12'}",
        f"Correo: {datos_inst.get('correo') or 'Uensanjose4@Gmail.Com'}",
        f"Cod. Dea {datos_inst.get('cod_dea') or 'OD12431208'}",
        f'{municipio}-{parroquia}',
    )
    for texto in lineas:
        p = contenedor.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.line_spacing = 1.0
        run = p.add_run(str(texto))
        run.font.name = 'Arial'
        run.font.size = Pt(10)

    _agregar_escudo_centrado(
        contenedor,
        Cm(1.7),
        ruta_escudo=_ruta_escudo_boleta(datos_inst),
    )


def _configurar_cabecera_pie_pagina(
    section,
    incluir_membrete=True,
    incluir_franja_pie=True,
):
    """
    Configura el encabezado (section.header) y el pie de página (section.footer)
    de la sección de Word para que aparezcan en todas las páginas.

    Encabezado:
      - membrete_mppe.png alineado a la izquierda
      - escudo_estado.png centrado debajo

    Pie de página:
      - franja_inferior.png a lo ancho completo, si se habilita
    """
    # ---------- Encabezado ----------
    header = section.header
    header.is_linked_to_previous = False

    for p in list(header.paragraphs):
        p._element.getparent().remove(p._element)

    if incluir_membrete:
        _agregar_membrete_oficial(header)

    # ---------- Pie de página ----------
    footer = section.footer
    footer.is_linked_to_previous = False

    for p in list(footer.paragraphs):
        p._element.getparent().remove(p._element)

    if not incluir_franja_pie:
        footer.add_paragraph()
        return

    p_pie = footer.add_paragraph()
    p_pie.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_pie.paragraph_format.space_before = Pt(2)
    p_pie.paragraph_format.space_after = Pt(0)

    if _FRANJA_PATH.is_file():
        try:
            p_pie.add_run().add_picture(str(_FRANJA_PATH), width=Inches(7.09))
        except Exception as e:
            logger.debug('No se pudo insertar franja_inferior.png en footer: %s', e)

def _agregar_cuerpo_constancia(doc, alumno: Alumnos, constancia: ConstanciaProsecucionFinal):
    """Genera el contenido formal de una constancia de prosecución."""
    datos_inst = _datos_institucionales(
        institucion_id=getattr(alumno, 'institucion_id', None)
    )

    # Nombre completo del alumno (apellidos y nombres con .title())
    nombre_alumno = ' '.join(
        p for p in [
            alumno.primer_apellido,
            alumno.segundo_apellido,
            alumno.primer_nombre,
            alumno.segundo_nombre,
        ] if p
    ).strip()
    nombre_alumno = _titulo_case(nombre_alumno) if nombre_alumno else '________________________________'

    # Documento de identidad del alumno (cedulas/literales en mayúsculas)
    cedula_alumno = (alumno.cedula_escolar or alumno.numero_documento_identidad or '__________').upper()

    # Municipio y Estado de nacimiento (.title())
    municipio_nac = _titulo_case(alumno.municipio_nacimiento or alumno.lugar_nacimiento)
    estado_nac = _titulo_case(alumno.entidad_federal_nacimiento)

    # Fecha de nacimiento
    if alumno.fecha_nacimiento:
        fecha_nac_str = (
            f"{alumno.fecha_nacimiento.day} de "
            f"{MESES[alumno.fecha_nacimiento.month - 1]} de "
            f"{alumno.fecha_nacimiento.year}"
        )
    else:
        fecha_nac_str = '__________'

    # Grado cursado y promovido
    grado_cursado = _frase_grado(constancia.grado_cursado)
    literal = (constancia.literal_final or '____').upper()
    periodo_escolar = constancia.periodo_escolar or '__________'
    grado_promovido = _frase_grado(constancia.promovido_al_grado)

    # 1. Título centrado (dos líneas separadas, negrita Arial 13pt)
    p_linea1 = doc.add_paragraph()
    p_linea1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_linea1.paragraph_format.space_before = Pt(0)
    p_linea1.paragraph_format.space_after = Pt(0)
    p_linea1.paragraph_format.line_spacing = 1.0

    r_t1 = p_linea1.add_run('CONSTANCIA DE PROSECUCIÓN')
    r_t1.font.name = 'Arial'
    r_t1.font.size = Pt(13)
    r_t1.font.bold = True

    p_linea2 = doc.add_paragraph()
    p_linea2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_linea2.paragraph_format.space_before = Pt(0)
    p_linea2.paragraph_format.space_after = Pt(12)
    p_linea2.paragraph_format.line_spacing = 1.0

    r_t2 = p_linea2.add_run('EN EL NIVEL DE EDUCACIÓN PRIMARIA')
    r_t2.font.name = 'Arial'
    r_t2.font.size = Pt(13)
    r_t2.font.bold = True

    # 2. Párrafo principal justificado (interlineado 1.5, campos en negrita y subrayados)
    p_cuerpo = doc.add_paragraph()
    p_cuerpo.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p_cuerpo.paragraph_format.line_spacing = 1.5
    p_cuerpo.paragraph_format.space_after = Pt(12)

    def add_run(p, text, bold=False, underline=False):
        r = p.add_run('' if text is None else str(text))
        r.font.name = 'Arial'
        r.font.size = Pt(11)
        if bold:
            r.font.bold = True
        if underline:
            r.font.underline = True
        return r

    add_run(p_cuerpo, "Quien suscribe ")
    add_run(p_cuerpo, datos_inst['director_institucion_nombre'], bold=True, underline=True)
    add_run(p_cuerpo, " titular de la Cédula de Identidad Nº V.- ")
    add_run(p_cuerpo, datos_inst['director_institucion_cedula'], bold=True, underline=True)
    add_run(p_cuerpo, " Director(a) de la Institución Educativa ")
    add_run(p_cuerpo, datos_inst['nombre_institucion'], bold=True, underline=True)
    add_run(p_cuerpo, ", ubicada en el Municipio ")
    add_run(p_cuerpo, datos_inst['municipio'], bold=True, underline=True)
    add_run(p_cuerpo, " de la Parroquia ")
    add_run(p_cuerpo, datos_inst['parroquia'], bold=True, underline=True)
    add_run(p_cuerpo, " adscrita al Centro de Desarrollo de la Calidad Educativa Estadal ")
    add_run(p_cuerpo, datos_inst['cdce_estadal'], bold=True, underline=True)
    add_run(p_cuerpo, ". Por la presente hace constar que el (la) estudiante ")
    add_run(p_cuerpo, nombre_alumno, bold=True, underline=True)
    add_run(p_cuerpo, ", titular de la Cédula Escolar Nº Cédula de Identidad Nº o Pasaporte Nº ")
    add_run(p_cuerpo, cedula_alumno, bold=True, underline=True)
    add_run(p_cuerpo, ", nacido (a) en el Municipio ")
    add_run(p_cuerpo, municipio_nac, bold=True, underline=True)
    add_run(p_cuerpo, " del Estado ")
    add_run(p_cuerpo, estado_nac, bold=True, underline=True)
    add_run(p_cuerpo, ", en fecha ")
    add_run(p_cuerpo, fecha_nac_str, bold=True, underline=True)
    add_run(p_cuerpo, ", cursó el ")
    add_run(p_cuerpo, grado_cursado, bold=True, underline=True)
    add_run(p_cuerpo, " Grado, correspondiéndole el literal ")
    add_run(p_cuerpo, literal, bold=True, underline=True)
    add_run(p_cuerpo, " durante el periodo escolar ")
    add_run(p_cuerpo, periodo_escolar, bold=True, underline=True)
    add_run(p_cuerpo, ", ")
    add_run(
        p_cuerpo,
        f"siendo promovido (a) al {grado_promovido} Grado del Nivel de Educación Primaria",
        bold=True,
    )
    add_run(p_cuerpo, ", previo cumplimiento de los requisitos establecidos en la normativa legal vigente.")

    # 3. Párrafo de expedición (alineado a la izquierda, interlineado 1.5)
    p_expedicion = doc.add_paragraph()
    p_expedicion.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_expedicion.paragraph_format.line_spacing = 1.5
    p_expedicion.paragraph_format.space_before = Pt(8)
    p_expedicion.paragraph_format.space_after = Pt(24)

    lugar_exp = _titulo_case(constancia.lugar_expedicion) or _titulo_case(datos_inst['municipio']) or '__________'
    fecha_exp = constancia.fecha_expedicion or timezone.localdate()

    add_run(p_expedicion, "Constancia que se expide en ")
    add_run(p_expedicion, lugar_exp, bold=True, underline=True)
    add_run(p_expedicion, ", a los ")
    add_run(p_expedicion, str(fecha_exp.day), bold=True, underline=True)
    add_run(p_expedicion, " días del mes de ")
    add_run(p_expedicion, MESES[fecha_exp.month - 1], bold=True, underline=True)
    add_run(p_expedicion, " de ")
    add_run(p_expedicion, str(fecha_exp.year), bold=True, underline=True)
    add_run(p_expedicion, ".")

    # 4. Tabla de firmas (2 columnas iguales con bordes finos negros, altura para firma y sello)
    table = doc.add_table(rows=5, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False

    tblPr = table._tbl.tblPr
    borders = parse_xml(
        '<w:tblBorders xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '  <w:top w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '  <w:left w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '  <w:bottom w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '  <w:right w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '  <w:insideH w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '  <w:insideV w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '</w:tblBorders>'
    )
    tblPr.append(borders)

    col_width = Cm(8.79)
    for row in table.rows:
        for cell in row.cells:
            cell.width = col_width

    filas_contenido = [
        [
            ("INSTITUCIÓN EDUCATIVA", True, WD_ALIGN_PARAGRAPH.CENTER),
            ("CENTRO DE DESARROLLO DE LA CALIDAD EDUCATIVA ESTADAL", True, WD_ALIGN_PARAGRAPH.CENTER),
        ],
        [
            ("DIRECTOR(A)", False, WD_ALIGN_PARAGRAPH.LEFT),
            ("DIRECTOR(A)", False, WD_ALIGN_PARAGRAPH.LEFT),
        ],
        [
            (f"Nombre y Apellido: {datos_inst['director_institucion_nombre']}", False, WD_ALIGN_PARAGRAPH.LEFT),
            (f"Nombre y Apellido: {datos_inst['director_cdce_nombre']}", False, WD_ALIGN_PARAGRAPH.LEFT),
        ],
        [
            (f"Número de C.I: {datos_inst['director_institucion_cedula']}", False, WD_ALIGN_PARAGRAPH.LEFT),
            (f"Número de C.I: {datos_inst['director_cdce_cedula']}", False, WD_ALIGN_PARAGRAPH.LEFT),
        ],
        [
            ("Firma y Sello:", False, WD_ALIGN_PARAGRAPH.LEFT),
            ("Firma y Sello:", False, WD_ALIGN_PARAGRAPH.LEFT),
        ],
    ]

    for idx, fila in enumerate(filas_contenido):
        row = table.rows[idx]
        for col_idx, (texto, es_negrita, alineacion) in enumerate(fila):
            cell = row.cells[col_idx]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            p = cell.paragraphs[0]
            p.alignment = alineacion
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.line_spacing = 1.15
            run = p.add_run('' if texto is None else str(texto))
            run.font.name = 'Arial'
            run.font.size = Pt(9.5)
            if es_negrita:
                run.font.bold = True

    table.rows[4].height = Cm(2.5)


def _configurar_documento_base(
    doc,
    incluir_membrete=True,
    incluir_franja_pie=True,
):
    """Configura sección, cabecera y pie de página de un documento Word."""
    _configurar_seccion(doc.sections[0])
    _configurar_cabecera_pie_pagina(
        doc.sections[0],
        incluir_membrete=incluir_membrete,
        incluir_franja_pie=incluir_franja_pie,
    )


def _configurar_documento_boleta(doc):
    """Configura una página Carta compacta sin franja tricolor en el pie."""
    _configurar_documento_base(
        doc,
        incluir_membrete=False,
        incluir_franja_pie=False,
    )
    section = doc.sections[0]
    section.top_margin = Cm(1.0)
    section.bottom_margin = Cm(1.0)
    section.left_margin = Cm(1.54)
    section.right_margin = Cm(1.54)
    section.header_distance = Cm(0.5)
    section.footer_distance = Cm(0.5)


def generar_docx_constancia_prosecucion(
    alumno: Alumnos,
    constancia: ConstanciaProsecucionFinal,
) -> io.BytesIO:
    """
    Genera una constancia individual en Word (.docx).
    Retorna un buffer io.BytesIO listo para enviar como FileResponse.
    """
    doc = docx.Document()
    _configurar_documento_base(doc)
    _agregar_cuerpo_constancia(doc, alumno, constancia)

    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer


def generar_docx_constancias_lote(
    constancias_queryset,
) -> Tuple[io.BytesIO, str]:
    """
    Genera un único documento Word (.docx) con todas las constancias del lote,
    insertando un salto de página después de cada estudiante.
    Retorna (io.BytesIO, filename).
    """
    doc = docx.Document()
    _configurar_documento_base(doc)

    constancias = list(constancias_queryset.select_related('alumno'))
    total = len(constancias)

    for idx, constancia in enumerate(constancias):
        alumno = constancia.alumno
        _agregar_cuerpo_constancia(doc, alumno, constancia)

        if idx < total - 1:
            doc.add_page_break()

    grado_nombre = 'Lote'
    seccion_nombre = 'General'
    if constancias:
        primera = constancias[0]
        if primera.grado_cursado:
            grado_nombre = get_valid_filename(primera.grado_cursado.replace(' ', '_'))
        try:
            inscripcion = primera.alumno.inscripciones.select_related('grupo__grado', 'grupo__seccion').first()
            if inscripcion and inscripcion.grupo:
                grado_nombre = get_valid_filename(inscripcion.grupo.grado.nombre_grado.replace(' ', '_'))
                seccion_nombre = get_valid_filename(inscripcion.grupo.seccion.nombre_seccion.replace(' ', '_'))
        except Exception:
            pass

    filename = f"Constancias_Prosecucion_{grado_nombre}_{seccion_nombre}.docx"
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer, filename


# ---------------------------------------------------------------------------
# Informe Descriptivo de Educación Primaria - Boletín Cualitativo (.docx)
# ---------------------------------------------------------------------------

ESCALA_CUALITATIVA = {
    'PL': 'Plenamente Logrado',
    'L': 'Logrado',
    'PM': 'Por Mejorar',
    'EP': 'En Proceso',
    'I': 'Iniciado',
}

INDICADORES = ('PL', 'L', 'PM', 'EP', 'I')

NOMBRES_LAPSOS_BOLETA = {
    1: 'PRIMER LAPSO PEDAGÓGICO',
    2: 'SEGUNDO LAPSO PEDAGÓGICO',
    3: 'TERCER LAPSO PEDAGÓGICO',
}

# Colores institucionales suaves
COLOR_FILA_ALTERNA = 'EEF2F7'
COLOR_BORDE_SUTIL = '666666'


def _set_table_borders(table, color='000000', sz='4'):
    """Aplica bordes finos uniformes a una tabla de python-docx."""
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'  <w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def _set_cell_shading(cell, fill_hex):
    """Aplica color de fondo a una celda de tabla."""
    tcPr = cell._tc.get_or_add_tcPr()
    shading = parse_xml(
        f'<w:shd xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" w:fill="{fill_hex}"/>'
    )
    tcPr.append(shading)


def _no_outer_borders(table):
    """Elimina todos los bordes de una tabla (bloque de firmas)."""
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        '<w:tblBorders xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '  <w:top w:val="nil"/>'
        '  <w:left w:val="nil"/>'
        '  <w:bottom w:val="nil"/>'
        '  <w:right w:val="nil"/>'
        '  <w:insideH w:val="nil"/>'
        '  <w:insideV w:val="nil"/>'
        '</w:tblBorders>'
    )
    tblPr.append(borders)


def _set_table_border_edge(table, edge, value):
    borders = table._tbl.tblPr.find(qn('w:tblBorders'))
    border = borders.find(qn(f'w:{edge}')) if borders is not None else None
    if border is not None:
        border.set(qn('w:val'), value)


def _calcular_edad(fecha_nacimiento) -> str:
    """Calcula la edad en años a partir de una fecha de nacimiento."""
    if not fecha_nacimiento:
        return ''
    hoy = date.today()
    return str(
        hoy.year - fecha_nacimiento.year
        - ((hoy.month, hoy.day) < (fecha_nacimiento.month, fecha_nacimiento.day))
    )


def _formato_fecha_fecha(fecha) -> str:
    """Formatea una fecha como DD/MM/YYYY o devuelve '' si es None."""
    if not fecha:
        return ''
    return fecha.strftime('%d/%m/%Y')


def _nombre_alumno_title(alumno) -> str:
    """Nombre completo del alumno normalizado con .title()."""
    partes = [
        getattr(alumno, 'primer_nombre', None),
        getattr(alumno, 'segundo_nombre', None),
        getattr(alumno, 'primer_apellido', None),
        getattr(alumno, 'segundo_apellido', None),
    ]
    nombre = ' '.join(p for p in partes if p).strip()
    return nombre.title() if nombre else ''


def _cedula_alumno(alumno) -> str:
    """Cédula escolar o documento de identidad del alumno."""
    return (
        getattr(alumno, 'cedula_escolar', None)
        or getattr(alumno, 'numero_documento_identidad', None)
        or ''
    )


def _rellenar_celda_etiqueta_valor(cell, etiqueta, valor, ancho, negrita_etiqueta=True, blanco=False):
    """Rellena una celda con 'Etiqueta: Valor' usando la etiqueta en negrita."""
    cell.width = ancho
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.0
    r_lbl = p.add_run(f'{etiqueta} ')
    r_lbl.font.name = 'Arial'
    r_lbl.font.size = Pt(9.5)
    r_lbl.font.bold = negrita_etiqueta
    if blanco:
        r_lbl.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    r_val = p.add_run('' if valor is None else str(valor))
    r_val.font.name = 'Arial'
    r_val.font.size = Pt(9.5)
    if blanco:
        r_val.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        r_val.font.bold = True


def _rellenar_celda_texto_multi(cell, texto, ancho, tamano=10, primera=True):
    """Rellena una celda con texto multilínea (soporta saltos de línea \n)."""
    cell.width = ancho
    cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
    lineas = ('' if texto is None else str(texto)).split('\n')
    primera_linea = primera
    for linea in lineas:
        if primera_linea:
            p = cell.paragraphs[0]
            primera_linea = False
        else:
            p = cell.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        r = p.add_run(str(linea))
        r.font.name = 'Arial'
        r.font.size = Pt(tamano)


def _rellenar_celda_centrado(cell, texto, negrita=False, tamano=9.5):
    """Rellena una celda con texto centrado."""
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run('' if texto is None else str(texto))
    r.font.name = 'Arial'
    r.font.size = Pt(tamano)
    r.font.bold = negrita


def _agregar_cuerpo_boleta_cualitativa(
    doc,
    alumno: Alumnos,
    periodo,
    evaluaciones,
    datos_grupo: Optional[dict] = None,
    aprendizajes_alcanzados=None,
    datos_institucionales: Optional[dict] = None,
):
    """Genera el contenido completo del Informe Descriptivo de Educación Primaria.

    Usa tablas independientes con anchos fijos exactos (total 18.5 cm)
    para evitar desajustes de columnas en Word.
    """
    datos_inst = datos_institucionales or _datos_institucionales(
        institucion_id=getattr(alumno, 'institucion_id', None)
    )
    datos_grupo = datos_grupo or {}

    # ---------- Datos del lapso ----------
    numero_lapso = getattr(periodo, 'numero_periodo', 1) or 1
    lapso_titulo = NOMBRES_LAPSOS_BOLETA.get(numero_lapso, f'LAPSO {numero_lapso}')
    anio_actual = date.today().year
    periodo_raw = (
        datos_grupo.get('periodo_escolar')
        or f'{anio_actual}-{anio_actual + 1}'
    )
    # Limpiar prefijo duplicado: "AÑO ESCOLAR: Año Escolar 2026-2027" -> "AÑO ESCOLAR: 2026-2027"
    periodo_escolar = periodo_raw.replace('Año Escolar ', '').replace('Año escolar ', '').strip()

    # ---------- Datos del estudiante ----------
    nombre_alumno = _nombre_alumno_title(alumno)
    cedula = _cedula_alumno(alumno)
    grado_txt = datos_grupo.get('grado') or ''
    seccion_txt = datos_grupo.get('seccion') or ''
    fecha_nac = getattr(alumno, 'fecha_nacimiento', None)
    edad_num = _calcular_edad_num(fecha_nac)
    edad_txt = '—' if edad_num is None or edad_num < 0 else str(edad_num)
    fecha_nac_txt = _formato_fecha_fecha(fecha_nac)
    representante_txt = datos_grupo.get('representante') or ''
    docente_txt = datos_grupo.get('docente') or ''
    pa_txt = datos_grupo.get('proyecto_aprendizaje') or ''
    area_personal_txt = getattr(alumno, 'observaciones', None) or ''

    # ---------- Sugerencias ----------
    sugerencias_items = []
    for ap in (aprendizajes_alcanzados or []):
        if isinstance(ap, dict) and ap.get('sugerencias'):
            s = str(ap['sugerencias']).strip()
            if s and s not in sugerencias_items:
                sugerencias_items.append(s)
    for ev in (evaluaciones or []):
        s = getattr(ev, 'sugerencias', None) or ''
        s = s.strip()
        if s and s not in sugerencias_items:
            sugerencias_items.append(s)
    sugerencias_txt = '\n'.join(sugerencias_items)

    # ---------- Criterios para la matriz ----------
    filas_criterios = []
    criterios_vistos = set()

    for ev in (evaluaciones or []):
        criterio_obj = getattr(ev, 'criterio', None)
        criterio_id = getattr(ev, 'criterio_id', None)
        if criterio_id:
            criterios_vistos.add(criterio_id)
        desc = (
            getattr(criterio_obj, 'descripcion_criterio', '')
            if criterio_obj
            else ''
        ) or 'Criterio de evaluación'
        desc = desc[0].upper() + desc[1:] if desc else desc
        indicador = (getattr(ev, 'indicador', '') or '').strip().upper()
        filas_criterios.append({
            'descripcion': desc,
            'indicador': indicador,
        })

    for ap in (aprendizajes_alcanzados or []):
        if not isinstance(ap, dict):
            continue
        cid = ap.get('criterio_id')
        if cid and cid in criterios_vistos:
            continue
        desc = (ap.get('criterio_nombre') or ap.get('texto') or '').strip()
        if not desc:
            continue
        desc = desc[0].upper() + desc[1:] if desc else desc
        indicador = (ap.get('indicador') or '').strip().upper()
        filas_criterios.append({
            'descripcion': desc,
            'indicador': indicador,
        })

    # Mínimo visual equilibrado: 6 a 8 filas de criterios
    while len(filas_criterios) < 8:
        filas_criterios.append({
            'descripcion': '',
            'indicador': '',
        })

    # =======================================================================
    # CUERPO DEL DOCUMENTO
    # =======================================================================

    _agregar_membrete_boleta(doc, datos_inst)

    # ---- Título del documento ----
    p_titulo = doc.add_paragraph()
    p_titulo.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_titulo.paragraph_format.space_before = Pt(4)
    p_titulo.paragraph_format.space_after = Pt(0)
    p_titulo.paragraph_format.line_spacing = 1.0
    r_t1 = p_titulo.add_run('INFORME DESCRIPTIVO DE EDUCACIÓN PRIMARIA')
    r_t1.font.name = 'Arial'
    r_t1.font.size = Pt(14)
    r_t1.font.bold = True

    p_lapso = doc.add_paragraph()
    p_lapso.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_lapso.paragraph_format.space_before = Pt(0)
    p_lapso.paragraph_format.space_after = Pt(0)
    p_lapso.paragraph_format.line_spacing = 1.0
    r_l = p_lapso.add_run(str(lapso_titulo))
    r_l.font.name = 'Arial'
    r_l.font.size = Pt(12)
    r_l.font.bold = True

    p_anio = doc.add_paragraph()
    p_anio.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_anio.paragraph_format.space_before = Pt(0)
    p_anio.paragraph_format.space_after = Pt(3)
    p_anio.paragraph_format.line_spacing = 1.0
    r_a = p_anio.add_run(f'AÑO ESCOLAR: {periodo_escolar}')
    r_a.font.name = 'Arial'
    r_a.font.size = Pt(11)
    r_a.font.bold = True

    # =======================================================================
    # FICHA DE IDENTIFICACIÓN: tres tablas contiguas sin celdas combinadas.
    # =======================================================================
    tabla_est_1a = doc.add_table(rows=1, cols=2)
    tabla_est_1a.alignment = WD_TABLE_ALIGNMENT.CENTER
    tabla_est_1a.autofit = False
    _set_table_borders(tabla_est_1a, color='444444', sz='4')
    _ajustar_ancho_tabla(tabla_est_1a, [Cm(12.5), Cm(6.0)])
    _rellenar_celda_etiqueta_valor(
        tabla_est_1a.cell(0, 0), 'ESTUDIANTE:', nombre_alumno, Cm(12.5)
    )
    _rellenar_celda_etiqueta_valor(
        tabla_est_1a.cell(0, 1), 'C.E./C.I.:', cedula, Cm(6.0)
    )
    _aplicar_padding_celdas(tabla_est_1a, top=25, bottom=25, left=70, right=70)
    _set_table_border_edge(tabla_est_1a, 'bottom', 'nil')

    tabla_est_1b = doc.add_table(rows=1, cols=4)
    tabla_est_1b.alignment = WD_TABLE_ALIGNMENT.CENTER
    tabla_est_1b.autofit = False
    _set_table_borders(tabla_est_1b, color='444444', sz='4')
    anchos_id_1b = [Cm(5.2), Cm(2.8), Cm(2.8), Cm(7.7)]
    _ajustar_ancho_tabla(tabla_est_1b, anchos_id_1b)
    for idx, (etiqueta, valor) in enumerate((
        ('Grado:', grado_txt),
        ('Sección:', seccion_txt),
        ('Edad:', edad_txt),
        ('Fecha de Nac.:', fecha_nac_txt),
    )):
        _rellenar_celda_etiqueta_valor(
            tabla_est_1b.cell(0, idx), etiqueta, valor, anchos_id_1b[idx]
        )
    _aplicar_padding_celdas(tabla_est_1b, top=25, bottom=25, left=55, right=55)
    _set_table_border_edge(tabla_est_1b, 'top', 'nil')
    _set_table_border_edge(tabla_est_1b, 'bottom', 'nil')

    tabla_est_1c = doc.add_table(rows=3, cols=1)
    tabla_est_1c.alignment = WD_TABLE_ALIGNMENT.CENTER
    tabla_est_1c.autofit = False
    _set_table_borders(tabla_est_1c, color='444444', sz='4')
    _ajustar_ancho_tabla(tabla_est_1c, [Cm(18.5)])
    for row_idx, (etiqueta, valor) in enumerate((
        ('Representante:', representante_txt),
        ('Docente del Grado:', docente_txt),
        ('P.A.:', pa_txt),
    )):
        _rellenar_celda_etiqueta_valor(
            tabla_est_1c.cell(row_idx, 0), etiqueta, valor, Cm(18.5)
        )
    _aplicar_padding_celdas(tabla_est_1c, top=25, bottom=25, left=70, right=70)
    _set_table_border_edge(tabla_est_1c, 'top', 'nil')

    # =======================================================================
    # TABLA 2: Evaluación Cualitativa (18.5 cm total, 6 columnas fijas)
    # Col 0: 13.0 cm | Cols 1-5: 1.1 cm cada una (5.5 cm) -> 13.0 + 5.5 = 18.5 cm
    # =======================================================================
    total_filas_b = 2 + len(filas_criterios)
    tabla_eval = doc.add_table(rows=total_filas_b, cols=6)
    tabla_eval.alignment = WD_TABLE_ALIGNMENT.CENTER
    tabla_eval.autofit = False
    _set_table_borders(tabla_eval, color='444444', sz='4')

    anchos_b = [Cm(13.0), Cm(1.1), Cm(1.1), Cm(1.1), Cm(1.1), Cm(1.1)]
    _ajustar_ancho_tabla(tabla_eval, anchos_b)

    # ---- Fila 0: Área Personal y cinco celdas limpias, sin combinaciones ----
    celda_area_h = tabla_eval.rows[0].cells[0]
    celda_area_h.width = anchos_b[0]
    celda_area_h.vertical_alignment = WD_ALIGN_VERTICAL.TOP
    p_area_h = celda_area_h.paragraphs[0]
    p_area_h.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_area_h.paragraph_format.space_before = Pt(0)
    p_area_h.paragraph_format.space_after = Pt(0)
    r_area_h = p_area_h.add_run('Área Personal:')
    r_area_h.font.name = 'Arial'
    r_area_h.font.size = Pt(9)
    r_area_h.font.bold = True
    p_area_txt = celda_area_h.add_paragraph()
    p_area_txt.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_area_txt.paragraph_format.space_before = Pt(0)
    p_area_txt.paragraph_format.space_after = Pt(0)
    p_area_txt.paragraph_format.line_spacing = 1.0
    r_area_txt = p_area_txt.add_run(str(area_personal_txt))
    r_area_txt.font.name = 'Arial'
    r_area_txt.font.size = Pt(8.5)
    tabla_eval.rows[0].height = Cm(1.4)
    tabla_eval.rows[0].height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST

    for c in range(1, 6):
        cell_c = tabla_eval.rows[0].cells[c]
        cell_c.width = anchos_b[c]
        cell_c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p_c = cell_c.paragraphs[0]
        p_c.paragraph_format.space_before = Pt(0)
        p_c.paragraph_format.space_after = Pt(0)
        p_c.paragraph_format.line_spacing = 1.0

    # ---- Fila 1: Aprendizajes Alcanzados | PL | L | PM | EP | I ----
    celda_ap_h = tabla_eval.rows[1].cells[0]
    celda_ap_h.width = anchos_b[0]
    _set_cell_shading(celda_ap_h, 'E8EEF5')
    p_ap_h = celda_ap_h.paragraphs[0]
    p_ap_h.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_ap_h.paragraph_format.space_before = Pt(1)
    p_ap_h.paragraph_format.space_after = Pt(1)
    r_ap_h = p_ap_h.add_run('Aprendizajes Alcanzados:')
    r_ap_h.font.name = 'Arial'
    r_ap_h.font.size = Pt(8.5)
    r_ap_h.font.bold = True

    for i, ind in enumerate(INDICADORES, start=1):
        cell = tabla_eval.rows[1].cells[i]
        cell.width = anchos_b[i]
        _set_cell_shading(cell, 'E8EEF5')
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1)
        r = p.add_run('' if ind is None else str(ind))
        r.font.name = 'Arial'
        r.font.size = Pt(8.5)
        r.font.bold = True

    # ---- Filas de criterios; las filas vacías usan menos alto ----
    for row_idx, item in enumerate(filas_criterios, start=2):
        row = tabla_eval.rows[row_idx]
        row.height = Cm(0.55 if item['descripcion'] else 0.4)
        row.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
        cell_desc = row.cells[0]
        cell_desc.width = anchos_b[0]
        cell_desc.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p_desc = cell_desc.paragraphs[0]
        p_desc.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p_desc.paragraph_format.space_before = Pt(0)
        p_desc.paragraph_format.space_after = Pt(0)
        p_desc.paragraph_format.line_spacing = 1.0
        descripcion = item['descripcion']
        r_desc = p_desc.add_run('' if descripcion is None else str(descripcion))
        r_desc.font.name = 'Arial'
        r_desc.font.size = Pt(8.5)

        indicador = item['indicador']
        for i, ind in enumerate(INDICADORES, start=1):
            cell = row.cells[i]
            cell.width = anchos_b[i]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            if indicador == ind:
                r = p.add_run('X')
                r.font.name = 'Arial'
                r.font.size = Pt(9)
                r.font.bold = True
            else:
                r = p.add_run('')
                r.font.name = 'Arial'
                r.font.size = Pt(9)
    _aplicar_padding_celdas(tabla_eval, top=10, bottom=10, left=45, right=45)

    # =======================================================================
    # TABLA 3: Sugerencias (18.5 cm total, 1 celda)
    # =======================================================================
    tabla_sug = doc.add_table(rows=1, cols=1)
    tabla_sug.alignment = WD_TABLE_ALIGNMENT.CENTER
    tabla_sug.autofit = False
    _set_table_borders(tabla_sug, color='444444', sz='4')
    _ajustar_ancho_tabla(tabla_sug, [Cm(18.5)])
    tabla_sug.rows[0].height = Cm(1.6)
    tabla_sug.rows[0].height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST

    celda_sug = tabla_sug.rows[0].cells[0]
    celda_sug.width = Cm(18.5)
    celda_sug.vertical_alignment = WD_ALIGN_VERTICAL.TOP

    # Primera línea: "Sugerencias:" en negrita
    p_sug_tit = celda_sug.paragraphs[0]
    p_sug_tit.paragraph_format.space_before = Pt(0)
    p_sug_tit.paragraph_format.space_after = Pt(0)
    p_sug_tit.paragraph_format.line_spacing = 1.0
    r_sug_tit = p_sug_tit.add_run('Sugerencias:')
    r_sug_tit.font.name = 'Arial'
    r_sug_tit.font.size = Pt(8.5)
    r_sug_tit.font.bold = True

    if sugerencias_txt:
        _rellenar_celda_texto_multi(
            celda_sug, sugerencias_txt, ancho=Cm(18.5), tamano=8.5, primera=False
        )
    _aplicar_padding_celdas(tabla_sug, top=35, bottom=35, left=80, right=80)

    # =======================================================================
    # LEYENDA LITERAL
    # =======================================================================
    p_ley = doc.add_paragraph()
    p_ley.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_ley.paragraph_format.space_before = Pt(0)
    p_ley.paragraph_format.space_after = Pt(3)
    p_ley.paragraph_format.line_spacing = 1.0
    r_ley = p_ley.add_run(
        'Criterios:   PL: Plenamente Logrado   |   L: Logrado   |   PM: Por Mejorar   |   EP: En Proceso   |   I: Iniciado'
    )
    r_ley.font.name = 'Arial'
    r_ley.font.size = Pt(8.5)

    # =======================================================================
    # TABLA 4: Firmas y Sello (18.5 cm total, 3 columnas, sin bordes visibles)
    # =======================================================================
    tabla_firmas = doc.add_table(rows=1, cols=3)
    tabla_firmas.alignment = WD_TABLE_ALIGNMENT.CENTER
    tabla_firmas.autofit = False
    _no_outer_borders(tabla_firmas)
    _ajustar_ancho_tabla(tabla_firmas, [Cm(6.5), Cm(5.5), Cm(6.5)])
    tabla_firmas.rows[0].height = Cm(2.0)
    tabla_firmas.rows[0].height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST

    for cell, cargo, nombre in (
        (tabla_firmas.cell(0, 0), 'Docente del Grado', docente_txt),
        (tabla_firmas.cell(0, 2), 'Directora / Director', datos_inst['director_institucion_nombre']),
    ):
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p_linea = cell.paragraphs[0]
        p_linea.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_linea.paragraph_format.space_before = Pt(0)
        p_linea.paragraph_format.space_after = Pt(0)
        run_linea = p_linea.add_run('__________________________')
        run_linea.font.name = 'Arial'
        run_linea.font.size = Pt(8)
        p_cargo = cell.add_paragraph()
        p_cargo.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cargo.paragraph_format.space_before = Pt(0)
        p_cargo.paragraph_format.space_after = Pt(0)
        run_cargo = p_cargo.add_run(cargo)
        run_cargo.font.name = 'Arial'
        run_cargo.font.size = Pt(8.5)
        run_cargo.font.bold = True
        p_nombre = cell.add_paragraph()
        p_nombre.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_nombre.paragraph_format.space_before = Pt(0)
        p_nombre.paragraph_format.space_after = Pt(0)
        run_nombre = p_nombre.add_run(str(nombre or ''))
        run_nombre.font.name = 'Arial'
        run_nombre.font.size = Pt(8)

    cell_sello = tabla_firmas.cell(0, 1)
    cell_sello.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    _rellenar_celda_centrado(cell_sello, 'Sello', tamano=8.5)

    # =======================================================================
    # FECHA DE ENTREGA (párrafo alineado a la izquierda, debajo de firmas)
    # =======================================================================
    hoy = date.today()
    fecha_entrega_txt = hoy.strftime('%d/%m/%Y')
    p_fe = doc.add_paragraph()
    p_fe.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_fe.paragraph_format.space_before = Pt(0)
    p_fe.paragraph_format.space_after = Pt(0)
    p_fe.paragraph_format.line_spacing = 1.0
    r_fe_lbl = p_fe.add_run('Fecha de entrega: ')
    r_fe_lbl.font.name = 'Arial'
    r_fe_lbl.font.size = Pt(9.5)
    r_fe_lbl.font.bold = True
    r_fe_val = p_fe.add_run(str(fecha_entrega_txt))
    r_fe_val.font.name = 'Arial'
    r_fe_val.font.size = Pt(9.5)


def _calcular_edad_num(fecha_nacimiento) -> Optional[int]:
    """Calcula la edad en años; retorna None si no hay fecha de nacimiento."""
    if not fecha_nacimiento:
        return None
    hoy = date.today()
    return hoy.year - fecha_nacimiento.year - (
        (hoy.month, hoy.day) < (fecha_nacimiento.month, fecha_nacimiento.day)
    )


def _ajustar_ancho_tabla(table, anchos_cm):
    """Establece anchos fijos de columna para todas las filas de una tabla."""
    for c_idx, ancho in enumerate(anchos_cm):
        table.columns[c_idx].width = ancho
    for row in table.rows:
        for c_idx, ancho in enumerate(anchos_cm):
            if c_idx < len(row.cells):
                row.cells[c_idx].width = ancho


def _aplicar_padding_celdas(table, top=60, bottom=60, left=100, right=100):
    """Aplica padding interno (en dxa) a todas las celdas de una tabla."""
    for row in table.rows:
        for cell in row.cells:
            tcPr = cell._tc.get_or_add_tcPr()
            # Eliminar márgenes existentes si los hay
            for tag in ('w:tcMar',):
                for el in tcPr.findall(qn(tag)):
                    tcPr.remove(el)
            tcMar = parse_xml(
                f'<w:tcMar xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                f'  <w:top w:w="{top}" w:type="dxa"/>'
                f'  <w:left w:w="{left}" w:type="dxa"/>'
                f'  <w:bottom w:w="{bottom}" w:type="dxa"/>'
                f'  <w:right w:w="{right}" w:type="dxa"/>'
                f'</w:tcMar>'
            )
            tcPr.append(tcMar)


def generar_docx_boleta_cualitativa(
    alumno: Alumnos,
    periodo,
    evaluaciones,
    datos_grupo: Optional[dict] = None,
    aprendizajes_alcanzados=None,
) -> io.BytesIO:
    """Genera una Boleta Informativa de Evaluación Cualitativa individual en Word (.docx)."""
    doc = docx.Document()
    _configurar_documento_boleta(doc)
    _agregar_cuerpo_boleta_cualitativa(
        doc,
        alumno=alumno,
        periodo=periodo,
        evaluaciones=evaluaciones,
        datos_grupo=datos_grupo,
        aprendizajes_alcanzados=aprendizajes_alcanzados,
    )

    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer


def generar_docx_boletas_lote(
    items,
    filename='Boletas_Cualitativas_Lote.docx',
) -> Tuple[io.BytesIO, str]:
    """
    Genera un único documento Word (.docx) con múltiples boletas cualitativas,
    insertando un salto de página entre estudiantes.
    ``items`` es una secuencia de tuplas (alumno, periodo, evaluaciones, datos_grupo, aprendizajes).
    """
    doc = docx.Document()
    _configurar_documento_boleta(doc)
    datos_inst_cache = {}

    lista = list(items)
    total = len(lista)
    for idx, (alumno, periodo, evaluaciones, datos_grupo, aprendizajes) in enumerate(lista):
        inst_id = getattr(alumno, 'institucion_id', None) or 1
        if inst_id not in datos_inst_cache:
            datos_inst_cache[inst_id] = _datos_institucionales(institucion_id=inst_id)
        _agregar_cuerpo_boleta_cualitativa(
            doc,
            alumno=alumno,
            periodo=periodo,
            evaluaciones=evaluaciones,
            datos_grupo=datos_grupo,
            aprendizajes_alcanzados=aprendizajes,
            datos_institucionales=datos_inst_cache[inst_id],
        )
        if idx < total - 1:
            doc.add_page_break()

    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer, filename
