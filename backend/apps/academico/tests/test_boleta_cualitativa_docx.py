"""
Tests unitarios para la exportación de Boleta Informativa de Evaluación Cualitativa
en formato Word (.docx).

Cubren:
  1. Descarga HTTP 200 de boleta .docx con criterios, valoraciones y sugerencias.
  2. Manejo seguro (HTTP 200 sin error 500) cuando existen campos legacy nulos
     o el estudiante no tiene inscripción/docente/criterios evaluados.
  3. Generación en lote con saltos de página entre estudiantes.
"""

import io
from datetime import date, timedelta

import docx
import pytest
from docx.enum.text import WD_ALIGN_PARAGRAPH
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.academico import reports_docx
from apps.academico.models import (
    Alumnos,
    CriterioEvaluacion,
    CriterioPeriodo,
    EvaluacionLapsoCriterio,
    GruposAcademicos,
    Inscripciones,
    PeriodoCalificacion,
)
from apps.academico.reports_docx import generar_docx_boletas_lote
from apps.core.models import (
    GradosAcademicos,
    NivelesEducativos,
    PeriodosAcademicos,
    Secciones,
    Turnos,
    Usuarios,
)


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def admin_user(tablas_legacy):
    return Usuarios.objects.create(
        nombre_usuario='admin_boleta_docx',
        clave_hash='pbkdf2_sha256$260000$test$testhash',
        email='admin_boleta_docx@test.com',
        rol='admin',
        activo=True,
    )


@pytest.fixture
def crear_grupo_boleta_lote(tablas_legacy, tablas_academicas_boleta):
    def crear_grupo(nombre_nivel='Primaria'):
        nivel = NivelesEducativos.objects.create(nombre_nivel=nombre_nivel)
        turno = Turnos.objects.create(nombre_turno='Mañana')
        grado = GradosAcademicos.objects.create(
            nombre_grado='Segundo Grado',
            id_nivel=nivel,
            orden=2,
        )
        seccion = Secciones.objects.create(nombre_seccion='B')
        periodo_escolar = PeriodosAcademicos.objects.create(
            codigo_periodo=f'2025-2026-BOLETA-{nombre_nivel}',
            nombre_periodo='Año Escolar 2025-2026',
            fecha_inicio=date(2025, 9, 15),
            fecha_fin=date(2026, 7, 15),
            activo=True,
        )
        grupo = GruposAcademicos.objects.create(
            grado=grado,
            seccion=seccion,
            turno=turno,
            periodo=periodo_escolar,
            nivel=nivel,
        )
        periodo_calificacion = PeriodoCalificacion.objects.create(
            numero_periodo=2,
            fecha_limite=timezone.now() + timedelta(days=30),
            activo_manual=True,
        )
        return {
            'grado': grado,
            'grupo': grupo,
            'periodo_escolar': periodo_escolar,
            'periodo_calificacion': periodo_calificacion,
            'seccion': seccion,
        }

    return crear_grupo


def crear_alumno_inscrito(grupo, sufijo, nombre):
    alumno = Alumnos.objects.create(
        primer_nombre=nombre,
        primer_apellido='Estudiante',
        cedula_escolar=f'CE-LOTE-{sufijo}',
        numero_documento_identidad=f'V-LOTE-{sufijo}',
        fecha_nacimiento=date(2017, 3, 14),
        genero='F',
        fecha_inscripcion_inicial=date(2025, 9, 16),
    )
    Inscripciones.objects.create(
        alumno=alumno,
        grupo=grupo,
        fecha_inscripcion=timezone.now(),
        estado_inscripcion='Activa',
    )
    return alumno


@pytest.fixture
def tablas_academicas_boleta(transactional_db):
    """Crea las tablas legacy académicas necesarias y las limpia en teardown."""
    modelos = [
        PeriodosAcademicos,
        NivelesEducativos,
        Secciones,
        Turnos,
        GradosAcademicos,
        GruposAcademicos,
        Inscripciones,
    ]
    existentes = connection.introspection.table_names()
    creadas = []
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_keys = OFF')  # nosec B608
    try:
        with connection.schema_editor() as schema_editor:
            for modelo in modelos:
                if modelo._meta.db_table not in existentes:
                    schema_editor.create_model(modelo)
                    creadas.append(modelo)
    finally:
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_keys = ON')  # nosec B608

    yield

    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_keys = OFF')  # nosec B608
    try:
        with connection.schema_editor() as schema_editor:
            for modelo in reversed(creadas):
                if modelo._meta.db_table in connection.introspection.table_names():
                    schema_editor.delete_model(modelo)
    finally:
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_keys = ON')  # nosec B608


@pytest.mark.django_db
class TestBoletaCualitativaDocx:
    """Pruebas de generación y descarga de Boleta Cualitativa en Word (.docx)."""

    def test_descarga_boleta_docx_con_criterios_y_sugerencias(
        self, api_client, admin_user, tablas_academicas_boleta
    ):
        nivel = NivelesEducativos.objects.create(nombre_nivel='Primaria')
        turno = Turnos.objects.create(nombre_turno='Mañana')
        grado = GradosAcademicos.objects.create(nombre_grado='Tercer Grado', id_nivel=nivel, orden=3)
        seccion = Secciones.objects.create(nombre_seccion='B')
        periodo_acad, _ = PeriodosAcademicos.objects.get_or_create(
            codigo_periodo='2025-2026-BOL',
            defaults={
                'nombre_periodo': 'Año Escolar 2025-2026',
                'fecha_inicio': date(2025, 9, 15),
                'fecha_fin': date(2026, 7, 15),
                'activo': True,
            },
        )
        grupo = GruposAcademicos.objects.create(
            grado=grado,
            seccion=seccion,
            turno=turno,
            periodo=periodo_acad,
            nivel=nivel,
        )
        alumno = Alumnos.objects.create(
            primer_nombre='Sofía',
            primer_apellido='Ramírez',
            cedula_escolar='CE-BOL-101',
            numero_documento_identidad='V-BOL-101',
            fecha_nacimiento=date(2017, 3, 14),
            genero='F',
            fecha_inscripcion_inicial=date(2025, 9, 16),
        )
        Inscripciones.objects.create(
            alumno=alumno,
            grupo=grupo,
            fecha_inscripcion=timezone.now(),
            estado_inscripcion='Activa',
        )
        periodo = PeriodoCalificacion.objects.create(
            numero_periodo=2,
            fecha_limite=timezone.now() + timedelta(days=30),
            activo_manual=True,
        )
        criterio = CriterioEvaluacion.objects.create(
            grupo=grupo,
            materia_nombre='Lengua',
            descripcion_criterio='Lee con fluidez y comprende textos narrativos.',
        )
        CriterioPeriodo.objects.create(criterio=criterio, periodo=periodo)
        EvaluacionLapsoCriterio.objects.create(
            alumno=alumno,
            criterio=criterio,
            periodo=periodo,
            indicador='PL',
            sugerencias='Excelente progreso en lectura comprensiva.',
        )

        api_client.force_authenticate(user=admin_user)
        for ruta in (
            f'/api/academico/calificaciones/boleta-cualitativa-excel/{alumno.pk}/{periodo.pk}/',
            f'/api/academico/calificaciones/boleta-cualitativa-docx/{alumno.pk}/{periodo.pk}/',
        ):
            response = api_client.get(ruta)
            assert response.status_code == status.HTTP_200_OK  # nosec B101
            assert 'wordprocessingml.document' in response['Content-Type']  # nosec B101
            disposition = response.get('Content-Disposition', '')
            assert f'Boleta_CE-BOL-101_Lapso2.docx' in disposition  # nosec B101

            contenido = b''.join(response.streaming_content)
            doc = docx.Document(io.BytesIO(contenido))
            datos_inst = reports_docx._datos_institucionales()
            membrete_esperado = [
                'República Bolivariana De Venezuela',
                'Ministerio Del Poder Popular Para La Educación',
                datos_inst['nombre_institucion'],
                f"Dirección: {datos_inst['direccion']}",
                f"Correo: {datos_inst['correo']}",
                f"Cod. Dea {datos_inst['cod_dea']}",
                f"{datos_inst['municipio']}-{datos_inst['parroquia']}",
            ]
            assert [p.text for p in doc.paragraphs[:7]] == membrete_esperado  # nosec B101
            assert all(
                p.alignment == WD_ALIGN_PARAGRAPH.CENTER
                and p.paragraph_format.space_before.pt == 0
                and p.paragraph_format.space_after.pt == 1
                and p.runs[0].font.size.pt == 10
                for p in doc.paragraphs[:7]
            )  # nosec B101
            assert doc.paragraphs[7]._p.xpath('./w:r/w:drawing')  # nosec B101
            texto_completo = '\n'.join(
                [p.text for p in doc.paragraphs]
                + [
                    cell.text
                    for table in doc.tables
                    for row in table.rows
                    for cell in row.cells
                ]
            )
            hoy = date.today()
            edad_esperada = hoy.year - 2017
            if (hoy.month, hoy.day) < (3, 14):
                edad_esperada -= 1
            assert 'INFORME DESCRIPTIVO DE EDUCACIÓN PRIMARIA' in texto_completo  # nosec B101
            assert 'SEGUNDO LAPSO PEDAGÓGICO' in texto_completo  # nosec B101
            assert 'AÑO ESCOLAR: 2025-2026' in texto_completo  # nosec B101
            assert 'ESTUDIANTE:' in texto_completo  # nosec B101
            assert 'Sofía Ramírez' in texto_completo  # nosec B101
            assert 'C.E./C.I.:' in texto_completo  # nosec B101
            assert 'CE-BOL-101' in texto_completo  # nosec B101
            assert 'Grado:' in texto_completo  # nosec B101
            assert 'Tercer Grado' in texto_completo  # nosec B101
            assert 'Sección:' in texto_completo  # nosec B101
            assert 'Edad:' in texto_completo  # nosec B101
            assert f'Edad: {edad_esperada}' in texto_completo  # nosec B101
            assert 'Fecha de Nac.:' in texto_completo  # nosec B101
            assert '14/03/2017' in texto_completo  # nosec B101
            assert 'Representante:' in texto_completo  # nosec B101
            assert 'Docente del Grado:' in texto_completo  # nosec B101
            assert 'P.A.:' in texto_completo  # nosec B101
            assert 'Área Personal:' in texto_completo  # nosec B101
            assert 'Criterios' in texto_completo  # nosec B101
            assert 'Aprendizajes Alcanzados:' in texto_completo  # nosec B101
            assert 'Lee con fluidez y comprende textos narrativos.' in texto_completo  # nosec B101
            assert 'PL' in texto_completo  # nosec B101
            assert 'L' in texto_completo  # nosec B101
            assert 'PM' in texto_completo  # nosec B101
            assert 'EP' in texto_completo  # nosec B101
            assert 'I' in texto_completo  # nosec B101
            assert 'X' in texto_completo  # nosec B101 (marca en la casilla del indicador)
            assert 'Sugerencias:' in texto_completo  # nosec B101
            assert 'Excelente progreso en lectura comprensiva.' in texto_completo  # nosec B101
            assert 'PL: Plenamente Logrado' in texto_completo  # nosec B101
            assert 'L: Logrado' in texto_completo  # nosec B101
            assert 'PM: Por Mejorar' in texto_completo  # nosec B101
            assert 'EP: En Proceso' in texto_completo  # nosec B101
            assert 'I: Iniciado' in texto_completo  # nosec B101
            assert 'Sello' in texto_completo  # nosec B101
            assert 'Fecha de entrega:' in texto_completo  # nosec B101
            assert all(table.autofit is False for table in doc.tables)  # nosec B101
            assert len(doc.tables) == 6  # nosec B101
            assert [
                (len(table.rows), len(table.columns))
                for table in doc.tables
            ] == [(1, 2), (1, 4), (3, 1), (10, 6), (1, 1), (1, 3)]  # nosec B101
            assert [
                round(column.width.cm, 2)
                for column in doc.tables[0].columns
            ] == [12.5, 6.0]  # nosec B101
            assert [
                round(column.width.cm, 2)
                for column in doc.tables[1].columns
            ] == [5.2, 2.8, 2.8, 7.7]  # nosec B101
            assert [
                round(column.width.cm, 2)
                for column in doc.tables[3].columns
            ] == [13.0, 1.1, 1.1, 1.1, 1.1, 1.1]  # nosec B101
            assert [
                round(column.width.cm, 2)
                for column in doc.tables[5].columns
            ] == [6.5, 5.5, 6.5]  # nosec B101
            assert all(
                not row.xpath('./w:tc/w:tcPr/w:gridSpan | ./w:tc/w:tcPr/w:vMerge')
                for table in doc.tables
                for row in table._tbl.tr_lst
            )  # nosec B101
            assert all(
                len(row.tc_lst) == len(table.columns)
                for table in doc.tables
                for row in table._tbl.tr_lst
            )  # nosec B101
            body_elements = list(doc._element.body)
            id_table_positions = [
                body_elements.index(table._tbl) for table in doc.tables[:3]
            ]
            assert id_table_positions == list(range(
                id_table_positions[0], id_table_positions[0] + 3
            ))  # nosec B101
            assert [
                round(row.height.cm, 2)
                for row in doc.tables[3].rows[2:]
            ] == [0.55] + [0.4] * 7  # nosec B101
            assert round(doc.tables[4].rows[0].height.cm, 2) >= 1.6  # nosec B101
            assert len(doc.tables[5].rows) == 1  # nosec B101
            section = doc.sections[0]
            assert round(section.page_width.cm, 2) == 21.59  # nosec B101
            assert round(section.page_height.cm, 2) == 27.94  # nosec B101
            assert round(section.left_margin.cm, 2) == 1.54  # nosec B101
            assert round(section.right_margin.cm, 2) == 1.54  # nosec B101
            assert round(section.top_margin.cm, 2) == 1.0  # nosec B101
            assert round(section.bottom_margin.cm, 2) == 1.0  # nosec B101
            assert not section.footer._element.xpath('.//w:drawing')  # nosec B101
            assert not doc._element.body.xpath('.//w:br[@w:type="page"]')  # nosec B101
            if reports_docx._ESCUDO_PLANTEL_PATH.is_file():
                embedded_images = {
                    doc.part.related_parts[
                        shape._inline.graphic.graphicData.pic.blipFill.blip.embed
                    ].blob
                    for shape in doc.inline_shapes
                }
                assert reports_docx._ESCUDO_PLANTEL_PATH.read_bytes() in embedded_images  # nosec B101
                assert round(doc.inline_shapes[0].width.cm, 2) == 1.7  # nosec B101

    def test_descarga_boleta_docx_con_campos_legacy_nulos_no_falla(
        self, api_client, admin_user, tablas_academicas_boleta
    ):
        """Sin inscripción, docente, representante o criterios evaluados -> HTTP 200."""
        alumno = Alumnos.objects.create(
            primer_nombre='Mateo',
            primer_apellido='López',
            cedula_escolar=None,
            numero_documento_identidad='V-BOL-NULL-1',
            fecha_nacimiento=date(2017, 8, 22),
            genero='M',
            fecha_inscripcion_inicial=date(2025, 9, 16),
        )
        periodo = PeriodoCalificacion.objects.create(
            numero_periodo=1,
            fecha_limite=timezone.now() + timedelta(days=30),
            activo_manual=True,
        )

        api_client.force_authenticate(user=admin_user)
        response = api_client.get(
            f'/api/academico/calificaciones/boleta-cualitativa-docx/{alumno.pk}/{periodo.pk}/'
        )
        assert response.status_code == status.HTTP_200_OK  # nosec B101
        assert 'wordprocessingml.document' in response['Content-Type']  # nosec B101
        contenido = b''.join(response.streaming_content)
        doc = docx.Document(io.BytesIO(contenido))
        assert len(doc.tables) >= 2  # nosec B101

    @pytest.mark.parametrize(
        'fecha_nacimiento',
        [None, date.today() + timedelta(days=1)],
        ids=['fecha-ausente', 'edad-negativa'],
    )
    def test_generar_docx_con_edad_no_calculable_muestra_guion(
        self, tablas_legacy, tablas_academicas_boleta, fecha_nacimiento
    ):
        alumno = Alumnos.objects.create(
            primer_nombre='Mateo',
            primer_apellido='López',
            numero_documento_identidad='V-BOL-EDAD',
            fecha_nacimiento=date(2017, 8, 22),
            genero='M',
            fecha_inscripcion_inicial=date(2025, 9, 16),
        )
        alumno.fecha_nacimiento = fecha_nacimiento
        periodo = PeriodoCalificacion.objects.create(
            numero_periodo=1,
            fecha_limite=timezone.now() + timedelta(days=30),
            activo_manual=True,
        )

        contenido, _ = generar_docx_boletas_lote([
            (alumno, periodo, [], {'grado': '1er Grado', 'seccion': 'A'}, []),
        ])
        doc = docx.Document(contenido)
        texto_completo = '\n'.join(
            cell.text
            for table in doc.tables
            for row in table.rows
            for cell in row.cells
        )

        assert 'Edad: —' in texto_completo  # nosec B101
        assert all(table.autofit is False for table in doc.tables)  # nosec B101

    def test_generar_docx_boletas_lote_con_saltos_de_pagina(
        self, tablas_legacy, tablas_academicas_boleta
    ):
        alumno1 = Alumnos.objects.create(
            primer_nombre='Ana',
            primer_apellido='Pérez',
            cedula_escolar='CE-LOTE-1',
            numero_documento_identidad='V-LOTE-1',
            fecha_nacimiento=date(2017, 1, 10),
            genero='F',
            fecha_inscripcion_inicial=date(2025, 9, 16),
        )
        alumno2 = Alumnos.objects.create(
            primer_nombre='Luis',
            primer_apellido='Díaz',
            cedula_escolar='CE-LOTE-2',
            numero_documento_identidad='V-LOTE-2',
            fecha_nacimiento=date(2017, 2, 10),
            genero='M',
            fecha_inscripcion_inicial=date(2025, 9, 16),
        )
        periodo = PeriodoCalificacion.objects.create(
            numero_periodo=1,
            fecha_limite=timezone.now() + timedelta(days=30),
            activo_manual=True,
        )

        buf, filename = generar_docx_boletas_lote([
            (alumno1, periodo, [], {'grado': '1er Grado', 'seccion': 'A'}, []),
            (alumno2, periodo, [], {'grado': '1er Grado', 'seccion': 'A'}, []),
        ])
        assert filename == 'Boletas_Cualitativas_Lote.docx'  # nosec B101
        doc = docx.Document(buf)
        xml_texto = doc._element.xml
        assert 'w:type="page"' in xml_texto  # nosec B101


@pytest.mark.django_db
class TestBoletasDescriptivasLote:
    endpoint = '/api/academico/boletas-descriptivas/lote/'

    def _params(self, datos, lapso=2):
        return {
            'grado': datos['grado'].pk,
            'seccion': datos['seccion'].pk,
            'periodo': datos['periodo_escolar'].pk,
            'lapso': lapso,
        }

    def _agregar_criterio_evaluado(self, datos, alumno, indicador='PL'):
        criterio = CriterioEvaluacion.objects.create(
            grupo=datos['grupo'],
            materia_nombre='Lengua',
            descripcion_criterio='Comprende textos apropiados a su grado.',
        )
        CriterioPeriodo.objects.create(
            criterio=criterio,
            periodo=datos['periodo_calificacion'],
        )
        EvaluacionLapsoCriterio.objects.create(
            alumno=alumno,
            criterio=criterio,
            periodo=datos['periodo_calificacion'],
            indicador=indicador,
            sugerencias='Continúa fortaleciendo la lectura.',
        )
        return criterio

    def test_descarga_lote_docx_con_multiples_alumnos_y_saltos(
        self, api_client, admin_user, crear_grupo_boleta_lote
    ):
        datos = crear_grupo_boleta_lote()
        alumnos = [
            crear_alumno_inscrito(datos['grupo'], 1, 'Ana'),
            crear_alumno_inscrito(datos['grupo'], 2, 'Luis'),
        ]
        criterio = CriterioEvaluacion.objects.create(
            grupo=datos['grupo'],
            materia_nombre='Lengua',
            descripcion_criterio='Comprende textos apropiados a su grado.',
        )
        CriterioPeriodo.objects.create(
            criterio=criterio,
            periodo=datos['periodo_calificacion'],
        )
        for alumno, indicador in zip(alumnos, ('PL', 'L')):
            EvaluacionLapsoCriterio.objects.create(
                alumno=alumno,
                criterio=criterio,
                periodo=datos['periodo_calificacion'],
                indicador=indicador,
                sugerencias='Continúa fortaleciendo la lectura.',
            )

        api_client.force_authenticate(user=admin_user)
        response = api_client.get(self.endpoint, self._params(datos))

        assert response.status_code == status.HTTP_200_OK  # nosec B101
        assert response['Content-Type'] == (
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        )  # nosec B101
        assert response['Content-Disposition'] == (
            'attachment; filename="Boletas_Descriptivas_Segundo_Grado_B_Lapso2.docx"'
        )  # nosec B101

        contenido = b''.join(response.streaming_content)
        doc = docx.Document(io.BytesIO(contenido))
        texto = '\n'.join(
            [parrafo.text for parrafo in doc.paragraphs]
            + [
                celda.text
                for tabla in doc.tables
                for fila in tabla.rows
                for celda in fila.cells
            ]
        )
        assert 'Ana Estudiante' in texto  # nosec B101
        assert 'Luis Estudiante' in texto  # nosec B101
        assert 'Comprende textos apropiados a su grado.' in texto  # nosec B101
        assert 'Continúa fortaleciendo la lectura.' in texto  # nosec B101
        assert sum(
            parrafo.text == 'República Bolivariana De Venezuela'
            for parrafo in doc.paragraphs
        ) == 2  # nosec B101
        assert doc._element.xml.count('w:type="page"') == 1  # nosec B101
        assert not doc.sections[0].footer._element.xpath('.//w:drawing')  # nosec B101
        if reports_docx._ESCUDO_PLANTEL_PATH.is_file():
            assert len(doc.inline_shapes) == 2  # nosec B101
            escudos = {
                doc.part.related_parts[
                    shape._inline.graphic.graphicData.pic.blipFill.blip.embed
                ].blob
                for shape in doc.inline_shapes
            }
            assert reports_docx._ESCUDO_PLANTEL_PATH.read_bytes() in escudos  # nosec B101

    def test_requiere_autenticacion_y_permiso_administrativo(
        self, api_client, tablas_legacy
    ):
        response = api_client.get(self.endpoint)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED  # nosec B101

        docente = Usuarios.objects.create(
            nombre_usuario='docente_boleta_lote',
            clave_hash='pbkdf2_sha256$260000$test$testhash',
            email='docente_boleta_lote@test.com',
            rol='profesor',
            activo=True,
        )
        api_client.force_authenticate(user=docente)
        response = api_client.get(self.endpoint)
        assert response.status_code == status.HTTP_403_FORBIDDEN  # nosec B101

    def test_rechaza_lapso_ausente_o_fuera_de_rango(
        self, api_client, admin_user, crear_grupo_boleta_lote
    ):
        datos = crear_grupo_boleta_lote()
        api_client.force_authenticate(user=admin_user)

        params = self._params(datos)
        params.pop('lapso')
        response = api_client.get(self.endpoint, params)
        assert response.status_code == status.HTTP_400_BAD_REQUEST  # nosec B101

        response = api_client.get(self.endpoint, self._params(datos, lapso=4))
        assert response.status_code == status.HTTP_400_BAD_REQUEST  # nosec B101

    def test_rechaza_nivel_preescolar(
        self, api_client, admin_user, crear_grupo_boleta_lote
    ):
        datos = crear_grupo_boleta_lote('Preescolar')
        api_client.force_authenticate(user=admin_user)

        response = api_client.get(self.endpoint, self._params(datos))

        assert response.status_code == status.HTTP_400_BAD_REQUEST  # nosec B101
        assert 'preescolar' in response.data['error'].lower()  # nosec B101

    def test_sin_estudiantes_activos_retorna_404(
        self, api_client, admin_user, crear_grupo_boleta_lote
    ):
        datos = crear_grupo_boleta_lote()
        api_client.force_authenticate(user=admin_user)

        response = api_client.get(self.endpoint, self._params(datos))

        assert response.status_code == status.HTTP_404_NOT_FOUND  # nosec B101
        assert response.data['error'] == (
            'No se encontraron estudiantes inscritos en el grado y sección seleccionados'
        )  # nosec B101

    def test_consultas_de_lote_no_crecen_por_cada_alumno(
        self, api_client, admin_user, crear_grupo_boleta_lote
    ):
        datos = crear_grupo_boleta_lote()
        alumnos = [
            crear_alumno_inscrito(datos['grupo'], indice, f'Estudiante{indice}')
            for indice in range(1, 21)
        ]
        for alumno in alumnos:
            self._agregar_criterio_evaluado(datos, alumno)

        Inscripciones.objects.exclude(alumno=alumnos[0]).update(
            estado_inscripcion='Inactiva',
        )
        api_client.force_authenticate(user=admin_user)

        with CaptureQueriesContext(connection) as consultas_un_alumno:
            response = api_client.get(self.endpoint, self._params(datos))
        assert response.status_code == status.HTTP_200_OK  # nosec B101

        Inscripciones.objects.filter(alumno__in=alumnos).update(
            estado_inscripcion='Activa',
        )
        with CaptureQueriesContext(connection) as consultas_veinte_alumnos:
            response = api_client.get(self.endpoint, self._params(datos))
        assert response.status_code == status.HTTP_200_OK  # nosec B101
        assert len(consultas_veinte_alumnos) <= len(consultas_un_alumno) + 1  # nosec B101
