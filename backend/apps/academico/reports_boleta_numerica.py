"""
Generador Word (.docx) de Boleta Consolidada para Media General (SRP).

Utiliza `python-docx` y `construir_boleta_consolidada` junto con los datos
institucionales de `Institucion` para generar una única boleta consolidada
con todas las asignaturas activas del estudiante.
"""

import io
import re
from typing import Optional, Tuple

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

from apps.academico.services.boleta_numerica import construir_boleta_consolidada
from apps.core.models import Institucion


def _set_cell_shading(cell, fill_hex: str):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)


def _set_table_borders(table, color='334155', sz='4'):
    tblPr = table._tbl.tblPr
    borders = OxmlElement('w:tblBorders')
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        el = OxmlElement(f'w:{edge}')
        el.set(qn('w:val'), 'single')
        el.set(qn('w:sz'), sz)
        el.set(qn('w:space'), '0')
        el.set(qn('w:color'), color)
        borders.append(el)
    tblPr.append(borders)


def _formato_nota(valor) -> str:
    if valor is None:
        return '—'
    num = float(valor)
    if num.is_integer():
        return str(int(num))
    return f'{num:.2f}'


def _condicion_texto(definitiva) -> str:
    if definitiva is None:
        return 'Pendiente'
    return 'Aprobado' if definitiva >= 10 else 'Aplazado'


def _datos_plantel(institucion_id: int) -> dict:
    inst = Institucion.objects.filter(pk=institucion_id).first()
    if inst is None and institucion_id != 1:
        inst = Institucion.objects.filter(pk=1).first()
    return {
        'nombre': getattr(inst, 'nombre', None) or 'Institución Educativa',
        'codigo_dea': getattr(inst, 'codigo_dea', None) or '—',
        'municipio': getattr(inst, 'municipio', None) or '—',
        'parroquia': getattr(inst, 'parroquia', None) or '—',
        'director_nombre': getattr(inst, 'director_nombre', None) or '_______________________',
    }


def generar_docx_boleta_numerica(
    alumno_id: int,
    grupo_id: int,
    institucion_id: int,
) -> Optional[Tuple[io.BytesIO, str]]:
    """Genera un documento .docx con la boleta consolidada de Media General."""
    inst_id = institucion_id or 1
    boleta = construir_boleta_consolidada(
        alumno_id=alumno_id,
        grupo_id=grupo_id,
        institucion_id=inst_id,
    )
    if boleta is None:
        return None

    plantel = _datos_plantel(inst_id)
    alumno = boleta['alumno']
    grupo = boleta['grupo']
    materias = boleta['materias']

    doc = docx.Document()
    section = doc.sections[0]
    section.top_margin = Cm(1.5)
    section.bottom_margin = Cm(1.5)
    section.left_margin = Cm(1.6)
    section.right_margin = Cm(1.6)

    # Encabezado oficial
    p_rep = doc.add_paragraph()
    p_rep.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_rep.paragraph_format.space_after = Pt(2)
    r_rep = p_rep.add_run(
        'REPÚBLICA BOLIVARIANA DE VENEZUELA\n'
        'MINISTERIO DEL PODER POPULAR PARA LA EDUCACIÓN\n'
    )
    r_rep.font.size = Pt(9)
    r_rep.bold = True

    r_inst = p_rep.add_run(f"{plantel['nombre'].upper()}\n")
    r_inst.font.size = Pt(11)
    r_inst.bold = True
    r_inst.font.color.rgb = RGBColor(2, 132, 199)

    r_sub = p_rep.add_run(
        f"Código DEA: {plantel['codigo_dea']}  |  "
        f"Municipio: {plantel['municipio']}  |  "
        f"Parroquia: {plantel['parroquia']}"
    )
    r_sub.font.size = Pt(8.5)

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(8)
    p_title.paragraph_format.space_after = Pt(8)
    r_title = p_title.add_run('BOLETA CONSOLIDADA DE CALIFICACIONES (MEDIA GENERAL)')
    r_title.bold = True
    r_title.font.size = Pt(11.5)
    r_title.font.color.rgb = RGBColor(15, 23, 42)

    # Datos del estudiante y período
    cedula = alumno.get('numero_documento_identidad') or alumno.get('cedula_escolar') or '—'
    p_datos = doc.add_paragraph()
    p_datos.paragraph_format.space_after = Pt(8)
    r_datos = p_datos.add_run(
        f"Estudiante: {alumno['nombre_completo']}     C.I.: {cedula}\n"
        f"Año / Grado: {grupo.get('grado') or '—'}     "
        f"Sección: {grupo.get('seccion') or '—'}     "
        f"Período Académico: {grupo.get('periodo') or '—'}"
    )
    r_datos.font.size = Pt(9.5)

    # Tabla única consolidada
    headers = [
        'N°',
        'Área de Formación / Materia',
        '1er Lapso',
        '2do Lapso',
        '3er Lapso',
        'Definitiva',
        'Condición',
    ]
    anchos = [Cm(1.0), Cm(6.8), Cm(1.9), Cm(1.9), Cm(1.9), Cm(2.0), Cm(2.3)]
    tabla = doc.add_table(rows=1, cols=len(headers))
    tabla.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tabla)

    hdr_cells = tabla.rows[0].cells
    for idx, titulo in enumerate(headers):
        cell = hdr_cells[idx]
        cell.width = anchos[idx]
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _set_cell_shading(cell, '0284C7')
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT if idx == 1 else WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(titulo)
        run.bold = True
        run.font.size = Pt(8.5)
        run.font.color.rgb = RGBColor(255, 255, 255)

    for idx_m, mat in enumerate(materias, start=1):
        row_cells = tabla.add_row().cells
        definitiva = mat.get('definitiva_redondeada')
        valores = [
            str(idx_m),
            mat['nombre'],
            _formato_nota(mat.get('lapso_1')),
            _formato_nota(mat.get('lapso_2')),
            _formato_nota(mat.get('lapso_3')),
            str(definitiva) if definitiva is not None else '—',
            _condicion_texto(definitiva),
        ]
        for idx_c, texto in enumerate(valores):
            cell = row_cells[idx_c]
            cell.width = anchos[idx_c]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            if idx_m % 2 == 0:
                _set_cell_shading(cell, 'F8FAFC')
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if idx_c == 1 else WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(texto)
            run.font.size = Pt(8.5)
            if idx_c in (5, 6) and definitiva is not None:
                run.bold = True
                run.font.color.rgb = (
                    RGBColor(16, 185, 129) if definitiva >= 10 else RGBColor(220, 38, 38)
                )

    # Fila final de Promedio General
    resumen_cells = tabla.add_row().cells
    resumen_cells[0].merge(resumen_cells[4])
    p_prom_lbl = resumen_cells[0].paragraphs[0]
    p_prom_lbl.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r_prom_lbl = p_prom_lbl.add_run('PROMEDIO GENERAL:')
    r_prom_lbl.bold = True
    r_prom_lbl.font.size = Pt(9)

    prom_general = boleta.get('promedio_general')
    resumen_cells[5].merge(resumen_cells[6])
    p_prom_val = resumen_cells[5].paragraphs[0]
    p_prom_val.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_prom_val = p_prom_val.add_run(f'{prom_general:.2f}' if prom_general is not None else '—')
    r_prom_val.bold = True
    r_prom_val.font.size = Pt(9.5)
    _set_cell_shading(resumen_cells[0], 'E0F2FE')
    _set_cell_shading(resumen_cells[5], 'E0F2FE')

    # Espacio de firmas
    p_espacio = doc.add_paragraph()
    p_espacio.paragraph_format.space_before = Pt(24)

    tabla_firmas = doc.add_table(rows=1, cols=2)
    tabla_firmas.alignment = WD_TABLE_ALIGNMENT.CENTER
    c_dir = tabla_firmas.rows[0].cells[0]
    c_doc = tabla_firmas.rows[0].cells[1]

    p_dir = c_dir.paragraphs[0]
    p_dir.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_dir = p_dir.add_run(f"___________________________\n{plantel['director_nombre']}\nDirector(a)")
    r_dir.font.size = Pt(9)

    p_doc = c_doc.paragraphs[0]
    p_doc.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_doc = p_doc.add_run('___________________________\nDocente Guía / Control de Estudios')
    r_doc.font.size = Pt(9)

    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)

    safe_ced = re.sub(r'[^A-Za-z0-9_-]', '_', str(cedula))
    filename = f'Boleta_Consolidada_{safe_ced}.docx'
    return buffer, filename
