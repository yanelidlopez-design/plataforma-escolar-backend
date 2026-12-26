"""Pruebas de aislamiento multi-tenant para los 4 flujos de enlaces públicos."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.academico.models import (
    Alumnos,
    ConfiguracionAsistenciaPublica,
    CriterioEvaluacion,
    CriterioPeriodo,
    GruposAcademicos,
    Inscripciones,
    PeriodoCalificacion,
    PeriodoInscripcion,
)
from apps.core.models import (
    CalificacionPublicaEnlace,
    GradosAcademicos,
    Institucion,
    NivelesEducativos,
    PeriodosAcademicos,
    Secciones,
    Turnos,
    Usuarios,
)
from apps.personal.models import Profesores, RegistroPublicoPersonal


def _fecha_laborable():
    hoy = timezone.localdate()
    if hoy.weekday() == 5:
        return hoy - timedelta(days=1)
    if hoy.weekday() == 6:
        return hoy - timedelta(days=2)
    return hoy


def _hacer_vigente(config):
    ahora = timezone.now()
    ConfiguracionAsistenciaPublica.objects.filter(pk=config.pk).update(
        fecha_vigencia_inicio=ahora - timedelta(hours=1),
        fecha_vigencia_fin=ahora + timedelta(hours=1),
    )


def _crear_usuario(nombre_usuario, email, password, rol, institucion):
    usuario = Usuarios(
        nombre_usuario=nombre_usuario,
        email=email,
        clave_hash='placeholder',
        rol=rol,
        activo=True,
        institucion=institucion,
    )
    usuario.set_password(password)
    usuario.save()
    return usuario


def _login_admin(client, nombre_usuario, password):
    res = client.post(
        '/api/core/token/',
        {'nombre_usuario': nombre_usuario, 'password': password},
        format='json',
    )
    assert res.status_code == status.HTTP_200_OK
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {res.data["access"]}')


@pytest.mark.django_db
class TestPublicLinksMultitenant:
    """Valida aislamiento multi-tenant en los 4 enlaces públicos."""

    def _setup_dos_colegios(self):
        inst1, _ = Institucion.objects.get_or_create(
            pk=1,
            defaults={'nombre': 'Colegio Uno Base', 'activo': True},
        )
        inst2, _ = Institucion.objects.get_or_create(
            pk=2,
            defaults={
                'nombre': 'Colegio Dos Excelencia',
                'municipio': 'Miranda',
                'parroquia': 'Calabozo',
                'cdce_estadal': 'CDCE Guárico',
                'activo': True,
            },
        )
        _crear_usuario('admin.inst1', 'admin1@test.test', 'ClaveSegura-2026!', 'admin', inst1)
        _crear_usuario('admin.inst2', 'admin2@test.test', 'ClaveSegura-2026!', 'admin', inst2)

        hoy = _fecha_laborable()
        periodo_1 = PeriodosAcademicos.objects.create(
            codigo_periodo='2025-2026-I1',
            nombre_periodo='2025-2026 Inst 1',
            fecha_inicio=hoy - timedelta(days=30),
            fecha_fin=hoy + timedelta(days=180),
            activo=True,
            institucion=inst1,
        )
        periodo_2 = PeriodosAcademicos.objects.create(
            codigo_periodo='2025-2026-I2',
            nombre_periodo='2025-2026 Inst 2',
            fecha_inicio=hoy - timedelta(days=30),
            fecha_fin=hoy + timedelta(days=180),
            activo=True,
            institucion=inst2,
        )

        nivel = NivelesEducativos.objects.create(nombre_nivel='Primaria')
        turno = Turnos.objects.create(nombre_turno='Mañana')
        seccion_a = Secciones.objects.create(nombre_seccion='A')
        seccion_b = Secciones.objects.create(nombre_seccion='B')

        grado_1 = GradosAcademicos.objects.create(
            id_nivel=nivel, nombre_grado='1er Grado', orden=1, institucion=inst1,
        )
        grado_2 = GradosAcademicos.objects.create(
            id_nivel=nivel, nombre_grado='2do Grado', orden=2, institucion=inst2,
        )

        grupo_1 = GruposAcademicos.objects.create(
            periodo=periodo_1, nivel=nivel, grado=grado_1, seccion=seccion_a, turno=turno,
            institucion=inst1,
        )
        grupo_2 = GruposAcademicos.objects.create(
            periodo=periodo_2, nivel=nivel, grado=grado_2, seccion=seccion_b, turno=turno,
            institucion=inst2,
        )

        return {
            'inst1': inst1,
            'inst2': inst2,
            'grupo_1': grupo_1,
            'grupo_2': grupo_2,
            'hoy': hoy,
        }

    def test_admin_inst2_crea_4_enlaces_con_institucion_2_y_nombre_correcto(self, tablas_legacy):
        datos = self._setup_dos_colegios()
        inst2 = datos['inst2']

        admin2 = APIClient()
        _login_admin(admin2, 'admin.inst2', 'ClaveSegura-2026!')

        ahora = timezone.now()
        # 1. PeriodoInscripcion
        res_insc = admin2.post(
            '/api/academico/periodos/',
            {
                'nombre': 'Inscripción 2026 Inst 2',
                'fecha_inicio': (ahora - timedelta(days=1)).isoformat(),
                'fecha_fin': (ahora + timedelta(days=10)).isoformat(),
                'activo_manual': True,
            },
            format='json',
        )
        assert res_insc.status_code == status.HTTP_201_CREATED
        periodo_insc = PeriodoInscripcion.objects.get(pk=res_insc.data['id'])
        assert periodo_insc.institucion_id == inst2.pk

        # 2. RegistroPublicoPersonal
        res_pers = admin2.post(
            '/api/core/registro-publico-personal/',
            {'activo': True},
            format='json',
        )
        assert res_pers.status_code == status.HTTP_201_CREATED
        enlace_pers = RegistroPublicoPersonal.objects.get(pk=res_pers.data['id'])
        assert enlace_pers.institucion_id == inst2.pk

        # 3. ConfiguracionAsistenciaPublica
        with patch('django.utils.timezone.localdate', return_value=datos['hoy']):
            res_asist = admin2.post('/api/core/asistencia-publica/', {}, format='json')
        assert res_asist.status_code in (status.HTTP_200_OK, status.HTTP_201_CREATED)
        config_asist = ConfiguracionAsistenciaPublica.objects.get(pk=res_asist.data['id_config'])
        _hacer_vigente(config_asist)
        assert config_asist.institucion_id == inst2.pk

        # 4. CalificacionPublicaEnlace
        PeriodoCalificacion.objects.get_or_create(
            numero_periodo=1,
            defaults={
                'activo_manual': True,
                'fecha_limite': timezone.now() + timedelta(days=30),
            },
        )
        res_calif = admin2.post(
            '/api/core/calificacion-publica/',
            {'activo': True, 'lapso_permitido': 1},
            format='json',
        )
        assert res_calif.status_code == status.HTTP_201_CREATED
        enlace_calif = CalificacionPublicaEnlace.objects.get(pk=res_calif.data['id'])
        assert enlace_calif.institucion_id == inst2.pk

        # Verificar que los endpoints públicos devuelven el nombre de Institución 2
        pub = APIClient()
        r_pers = pub.get(f'/api/core/registro-publico-personal/publico/{enlace_pers.token_acceso}/')
        assert r_pers.status_code == status.HTTP_200_OK
        assert r_pers.data['nombre_institucion'] == inst2.nombre
        assert r_pers.data['municipio'] == 'Miranda'

        with patch('django.utils.timezone.localdate', return_value=datos['hoy']):
            r_asist = pub.get(f'/api/core/asistencia-publica/publico/{config_asist.token_acceso}/')
        assert r_asist.status_code == status.HTTP_200_OK
        assert r_asist.data['nombre_institucion'] == inst2.nombre

        r_calif = pub.get(f'/api/core/calificacion-publica/publico/{enlace_calif.token_acceso}/')
        assert r_calif.status_code == status.HTTP_200_OK
        assert r_calif.data['nombre_institucion'] == inst2.nombre

    def test_inscripcion_externa_inst2_solo_muestra_grupos_inst2_y_guarda_alumno_en_inst2(self, tablas_legacy):
        datos = self._setup_dos_colegios()
        inst2 = datos['inst2']
        grupo_1 = datos['grupo_1']
        grupo_2 = datos['grupo_2']

        ahora = timezone.now()
        periodo = PeriodoInscripcion.objects.create(
            nombre='Periodo Inst 2',
            fecha_inicio=ahora - timedelta(days=1),
            fecha_fin=ahora + timedelta(days=5),
            activo_manual=True,
            institucion=inst2,
        )

        pub = APIClient()
        res_get = pub.get(f'/api/academico/inscripcion-externa/?token={periodo.token_acceso}')
        assert res_get.status_code == status.HTTP_200_OK
        html = res_get.content.decode('utf-8')
        assert inst2.nombre in html
        assert '2do Grado' in html
        assert '1er Grado' not in html

        # Intentar inscribir en grupo de Institución 1 debe fallar
        payload_base = {
            'primer_nombre': 'Lucía',
            'primer_apellido': 'Mendoza',
            'tipo_documento_identidad': 'V',
            'numero_documento_identidad': 'V-99110011',
            'fecha_nacimiento': '2016-05-10',
            'genero': 'Femenino',
            'representante': {
                'nombre': 'María',
                'apellido': 'Mendoza',
                'cedula': 'V-19110011',
                'telefono': '04141234567',
            },
            'parentesco': 'Madre',
        }
        res_cross = pub.post(
            f'/api/academico/inscripcion-externa/?token={periodo.token_acceso}',
            {**payload_base, 'id_grupo': grupo_1.id_grupo},
            format='json',
        )
        assert res_cross.status_code == status.HTTP_400_BAD_REQUEST

        # Inscribir en grupo de Institución 2 guarda alumno con institucion_id=2
        res_ok = pub.post(
            f'/api/academico/inscripcion-externa/?token={periodo.token_acceso}',
            {**payload_base, 'id_grupo': grupo_2.id_grupo},
            format='json',
        )
        assert res_ok.status_code == status.HTTP_201_CREATED
        alumno = Alumnos.objects.get(pk=res_ok.data['alumno_id'])
        assert alumno.institucion_id == inst2.pk

    def test_registro_personal_publico_inst2_crea_profesor_y_usuario_en_inst2(self, tablas_legacy):
        datos = self._setup_dos_colegios()
        inst2 = datos['inst2']

        enlace = RegistroPublicoPersonal.objects.create(activo=True, institucion=inst2)
        pub = APIClient()
        res = pub.post(
            f'/api/core/registro-publico-personal/registrar/?token={enlace.token_acceso}',
            {
                'cedula': 'V-25998877',
                'primer_nombre': 'Pedro',
                'primer_apellido': 'Navarro',
                'cargo': 'Profesor',
                'correo': 'pedro.navarro@inst2.test',
            },
            format='json',
        )
        assert res.status_code == status.HTTP_201_CREATED
        prof = Profesores.objects.get(cedula='V-25998877')
        assert prof.institucion_id == inst2.pk
        assert prof.id_usuario is not None
        assert prof.id_usuario.institucion_id == inst2.pk

    def test_asistencia_y_calificacion_publica_inst2_aisladas_de_inst1(self, tablas_legacy):
        datos = self._setup_dos_colegios()
        inst1 = datos['inst1']
        inst2 = datos['inst2']
        grupo_1 = datos['grupo_1']
        grupo_2 = datos['grupo_2']

        alumno_1 = Alumnos.objects.create(
            primer_nombre='Alumno',
            primer_apellido='Inst1',
            tipo_documento_identidad='V',
            numero_documento_identidad='V-81000001',
            fecha_nacimiento=timezone.now().date(),
            genero='Masculino',
            fecha_inscripcion_inicial=timezone.now().date(),
            estatus_general='Activo',
            institucion=inst1,
        )
        Inscripciones.objects.create(alumno=alumno_1, grupo=grupo_1, estado_inscripcion='Activa')

        # Asistencia pública de Institución 2
        config_asist_2 = ConfiguracionAsistenciaPublica.objects.create(
            fecha_dia=datos['hoy'],
            activo=True,
            institucion=inst2,
        )
        _hacer_vigente(config_asist_2)
        pub = APIClient()
        with patch('django.utils.timezone.localdate', return_value=datos['hoy']):
            res_grupos = pub.get(f'/api/academico/asistencia-publica/grupos/?token={config_asist_2.token_acceso}')
        assert res_grupos.status_code == status.HTTP_200_OK
        grupo_ids = {g['id_grupo'] for g in res_grupos.data}
        assert grupo_2.id_grupo in grupo_ids
        assert grupo_1.id_grupo not in grupo_ids

        with patch('django.utils.timezone.localdate', return_value=datos['hoy']):
            res_alumnos_cross = pub.get(
                f'/api/academico/asistencia-publica/alumnos/?token={config_asist_2.token_acceso}&grupo_id={grupo_1.id_grupo}'
            )
        assert res_alumnos_cross.status_code == status.HTTP_404_NOT_FOUND

        # Calificación pública de Institución 2
        periodo_calif, _ = PeriodoCalificacion.objects.get_or_create(
            numero_periodo=1,
            defaults={
                'activo_manual': True,
                'fecha_limite': timezone.now() + timedelta(days=30),
            },
        )
        criterio_1 = CriterioEvaluacion.objects.create(
            grupo=grupo_1, materia_nombre='Matemática', descripcion_criterio='Suma básica',
        )
        CriterioPeriodo.objects.create(criterio=criterio_1, periodo=periodo_calif)

        enlace_calif_2 = CalificacionPublicaEnlace.objects.create(
            activo=True,
            lapso_permitido=1,
            institucion=inst2,
        )
        res_calif_token = pub.get(
            f'/api/core/calificacion-publica/publico/{enlace_calif_2.token_acceso}/'
        )
        assert res_calif_token.status_code == status.HTTP_200_OK
        grados_ids = {g['id_grado'] for g in res_calif_token.data['grados_disponibles']}
        assert grupo_2.grado_id in grados_ids
        assert grupo_1.grado_id not in grados_ids

        res_calif_est_cross = pub.get(
            f'/api/core/calificacion-publica/publico/estudiantes/?token={enlace_calif_2.token_acceso}&grado={grupo_1.grado_id}&seccion={grupo_1.seccion_id}&lapso=1'
        )
        assert res_calif_est_cross.status_code == status.HTTP_404_NOT_FOUND

        res_calif_guardar_cross = pub.post(
            '/api/core/calificacion-publica/guardar/',
            {
                'token': enlace_calif_2.token_acceso,
                'grado': grupo_1.grado_id,
                'seccion': grupo_1.seccion_id,
                'lapso': 1,
                'alumnos_evaluaciones': [
                    {
                        'alumno_id': alumno_1.id_alumno,
                        'evaluaciones': [{'id_criterio': criterio_1.id, 'indicador': 'L'}],
                    }
                ],
            },
            format='json',
        )
        assert res_calif_guardar_cross.status_code == status.HTTP_404_NOT_FOUND
