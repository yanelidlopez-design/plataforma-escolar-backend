from datetime import date, timedelta
from io import StringIO

import pytest
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.core.files.storage import default_storage
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.academico.models import (
    Alumnos,
    AprendizajeAlcanzado,
    Asistencias,
    Calificaciones,
    ConfiguracionAsistenciaPublica,
    ConfiguracionInstitucional,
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


TABLAS_LEGACY_ADICIONALES = (
    PeriodosAcademicos,
    NivelesEducativos,
    Turnos,
    GradosAcademicos,
    Secciones,
    ConfiguracionPlantel,
    GruposAcademicos,
    Inscripciones,
    Calificaciones,
    Asistencias,
)


@pytest.fixture
def esquema_completo_legacy(tablas_legacy):
    existentes = set(connection.introspection.table_names())
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_keys = OFF')
    try:
        with connection.schema_editor() as editor:
            for modelo in TABLAS_LEGACY_ADICIONALES:
                if modelo is ConfiguracionPlantel and modelo._meta.db_table in existentes:
                    editor.delete_model(modelo)
                    existentes.remove(modelo._meta.db_table)
                if modelo._meta.db_table not in existentes:
                    editor.create_model(modelo)
    finally:
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_keys = ON')

    yield

    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_keys = OFF')
        for modelo in reversed(TABLAS_LEGACY_ADICIONALES):
            cursor.execute(f'DELETE FROM "{modelo._meta.db_table}"')  # nosec B608
        cursor.execute('PRAGMA foreign_keys = ON')


def crear_usuario(nombre, rol):
    return Usuarios.objects.create(
        nombre_usuario=nombre,
        clave_hash='not-used-in-this-test',
        email=f'{nombre}@example.test',
        rol=rol,
        activo=True,
    )


def token_demo(usuario):
    return str(RefreshToken.for_user(usuario).access_token)


@pytest.mark.django_db
def test_limpieza_sin_confirmar_aborta_sin_eliminar(tablas_legacy):
    admin = crear_usuario('admin1', 'admin')
    ConfiguracionInstitucional.objects.create(
        nombre_institucion='E.B. Creación San José',
    )
    RegistroPublicoPersonal.objects.create(activo=True)

    advertencia = StringIO()
    with pytest.raises(CommandError, match='Se requiere --confirmar'):
        call_command(
            'limpiar_datos_prueba',
            stdout=StringIO(),
            stderr=advertencia,
        )

    assert 'ADVERTENCIA' in advertencia.getvalue()
    assert Usuarios.objects.filter(pk=admin.pk).exists()
    assert RegistroPublicoPersonal.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_limpieza_confirmada_borra_operaciones_y_preserva_admin_config_y_catalogos(
    esquema_completo_legacy,
    tmp_path,
):
    admin1 = crear_usuario('admin1', 'admin')
    admin2 = crear_usuario('admin2', 'admin')
    usuario_prueba = crear_usuario('docente-prueba', 'profesor')
    direccion = Direcciones.objects.create(
        calle='Calle de prueba',
        ciudad='Calabozo',
        estado='Guárico',
    )
    personal = Profesores.objects.create(
        id_usuario=usuario_prueba,
        primer_nombre='Docente',
        primer_apellido='Prueba',
        cedula='V-90000001',
        cargo='Profesor',
    )
    alumno = Alumnos.objects.create(
        id_usuario=usuario_prueba,
        id_direccion_residencia=direccion,
        id_profesor_encargado=personal,
        primer_nombre='Alumno',
        primer_apellido='Prueba',
        tipo_documento_identidad='V',
        numero_documento_identidad='V-90000002',
        fecha_nacimiento=date(2015, 1, 1),
        genero='Femenino',
        fecha_inscripcion_inicial=date(2025, 9, 1),
        estatus_general='Activo',
    )
    nivel = NivelesEducativos.objects.create(nombre_nivel='Primaria')
    turno = Turnos.objects.create(nombre_turno='Mañana')
    periodo_escolar = PeriodosAcademicos.objects.create(
        codigo_periodo='2025-2026',
        nombre_periodo='2025-2026',
        fecha_inicio=date(2025, 9, 1),
        fecha_fin=date(2026, 7, 31),
        activo=True,
    )
    grado = GradosAcademicos.objects.create(
        id_nivel=nivel,
        nombre_grado='Primer grado',
        orden=1,
    )
    seccion = Secciones.objects.create(nombre_seccion='A')
    grupo = GruposAcademicos.objects.create(
        periodo=periodo_escolar,
        nivel=nivel,
        grado=grado,
        seccion=seccion,
        turno=turno,
        profesor_director=personal,
    )
    inscripcion = Inscripciones.objects.create(alumno=alumno, grupo=grupo)
    Calificaciones.objects.create(
        inscripcion=inscripcion,
        profesor=personal,
        calificacion='A',
    )
    Asistencias.objects.create(
        fecha=date(2025, 9, 2),
        alumno=alumno,
        grupo=grupo,
        estado='P',
        profesor_registro=personal,
    )
    representante = RepresentantesLegales.objects.create(
        primer_nombre='Representante',
        primer_apellido='Prueba',
        cedula='V-90000003',
        telefono_principal='04120000000',
    )
    AlumnoRepresentante.objects.create(
        alumno=alumno,
        representante=representante,
        parentesco='Madre',
    )
    HijosPersonal.objects.create(
        personal=personal,
        primer_nombre='Hijo',
        edad=4,
    )
    periodo_nota = PeriodoCalificacion.objects.create(
        numero_periodo=1,
        fecha_limite=timezone.now() + timedelta(days=1),
    )
    criterio = CriterioEvaluacion.objects.create(
        grupo=grupo,
        materia_nombre='Lengua',
        descripcion_criterio='Lee textos',
    )
    CriterioPeriodo.objects.create(criterio=criterio, periodo=periodo_nota)
    EvaluacionLapsoCriterio.objects.create(
        alumno=alumno,
        criterio=criterio,
        periodo=periodo_nota,
        indicador='L',
    )
    AprendizajeAlcanzado.objects.create(
        alumno=alumno,
        periodo=periodo_nota,
        texto='Aprendizaje de prueba',
    )
    ConstanciaProsecucionFinal.objects.create(
        alumno=alumno,
        periodo_escolar='2025-2026',
        literal_final='A',
    )
    periodo_inscripcion = PeriodoInscripcion.objects.create(
        fecha_inicio=timezone.now(),
        fecha_fin=timezone.now() + timedelta(days=1),
    )
    ConfiguracionAsistenciaPublica.objects.create(fecha_dia=date(2025, 1, 6))
    RegistroPublicoPersonal.objects.create(activo=True)
    CalificacionPublicaEnlace.objects.create(activo=True)
    BuzonSoporte.objects.create(asunto='Prueba', descripcion='Ticket de prueba')
    ConfiguracionPlantel.objects.create(nombre_plantel='Plantel conservado')
    ConfiguracionInstitucional.objects.create(
        nombre_institucion='E.B. Creación San José',
        director_institucion_nombre='Autoridad conservada',
    )

    catalogos_antes = {
        modelo: list(modelo.objects.order_by(modelo._meta.pk.name).values())
        for modelo in (
            PeriodosAcademicos,
            NivelesEducativos,
            GradosAcademicos,
            Secciones,
            Turnos,
        )
    }

    salida = StringIO()
    with override_settings(MEDIA_ROOT=tmp_path):
        reporte = Reporte.objects.create(
            id='reporte-prueba',
            modulo='alumnos',
            formato='pdf',
        )
        reporte.archivo.save('reporte-prueba.pdf', ContentFile(b'datos privados'))
        archivo_reporte = reporte.archivo.name

        call_command('limpiar_datos_prueba', confirmar=True, stdout=salida)
        assert not default_storage.exists(archivo_reporte)

    assert Usuarios.objects.count() == 2
    assert Usuarios.objects.filter(pk=admin1.pk, rol='admin').exists()
    assert Usuarios.objects.filter(pk=admin2.pk, rol='admin').exists()
    assert not Usuarios.objects.filter(pk=usuario_prueba.pk).exists()
    assert ConfiguracionInstitucional.objects.get().director_institucion_nombre == 'Autoridad conservada'
    assert ConfiguracionPlantel.objects.get().nombre_plantel == 'Plantel conservado'
    for modelo, datos_antes in catalogos_antes.items():
        assert list(modelo.objects.order_by(modelo._meta.pk.name).values()) == datos_antes

    assert periodo_inscripcion.pk is not None
    for modelo in (
        Reporte,
        EvaluacionLapsoCriterio,
        AprendizajeAlcanzado,
        ConstanciaProsecucionFinal,
        CriterioPeriodo,
        Calificaciones,
        Asistencias,
        Inscripciones,
        AlumnoRepresentante,
        HijosPersonal,
        CriterioEvaluacion,
        GruposAcademicos,
        PeriodoCalificacion,
        PeriodoInscripcion,
        ConfiguracionAsistenciaPublica,
        RegistroPublicoPersonal,
        CalificacionPublicaEnlace,
        BuzonSoporte,
        Alumnos,
        RepresentantesLegales,
        Profesores,
        Direcciones,
    ):
        assert modelo.objects.count() == 0, modelo.__name__
    assert 'Usuarios no administradores: 1' in salida.getvalue()
    assert 'Verificación correcta' in salida.getvalue()


@pytest.mark.django_db
def test_demo_no_recibe_datos_operativos_y_no_puede_escribir(tablas_legacy):
    client = APIClient()
    alumno = Alumnos.objects.create(
        primer_nombre='Dato',
        primer_apellido='Privado',
        tipo_documento_identidad='V',
        numero_documento_identidad='V-90100001',
        fecha_nacimiento=date(2015, 1, 1),
        genero='Femenino',
        fecha_inscripcion_inicial=date(2025, 9, 1),
        estatus_general='Activo',
    )
    Profesores.objects.create(
        primer_nombre='Docente',
        primer_apellido='Privado',
        cedula='V-90100002',
        cargo='Profesor',
    )
    BuzonSoporte.objects.create(asunto='PII', descripcion='No debe exponerse')
    RegistroPublicoPersonal.objects.create(activo=True)
    usuario_demo = crear_usuario('demo', 'demo')
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {token_demo(usuario_demo)}')

    perfil = client.get('/api/core/usuarios/me/')
    assert perfil.status_code == 200
    assert perfil.json()['rol'] == 'demo'

    for ruta in (
        '/api/academico/alumnos/',
        '/api/personal/personal/',
        '/api/core/buzon/',
        '/api/core/registro-publico-personal/',
    ):
        response = client.get(ruta)
        assert response.status_code == 200
        assert response.json() == {'count': 0, 'results': []}
        assert response['X-Demo-Mode'] == 'read-only'

    estadisticas = client.get('/api/academico/dashboard/estadisticas/')
    assert estadisticas.json() == {
        'alumnos_registrados': 0,
        'personal_registrado': 0,
        'asistencias_hoy': 0,
        'inscripciones_activas': 0,
    }
    exportacion = client.get('/api/academico/asistencias/exportar-csv/')
    assert exportacion.status_code == 204
    assert exportacion['X-Demo-Mode'] == 'read-only'

    for metodo, ruta in (
        ('post', '/api/core/buzon/'),
        ('put', '/api/core/buzon/1/'),
        ('patch', '/api/core/buzon/1/'),
        ('delete', '/api/core/buzon/1/'),
    ):
        respuesta = getattr(client, metodo)(ruta, data={}, format='json')
        assert respuesta.status_code == 403
        assert respuesta.json()['detail'] == (
            'Modo Exhibición: esta función es solo de lectura para demostración.'
        )

    assert Alumnos.objects.filter(pk=alumno.pk).exists()

    logout = client.post('/api/core/logout/')
    assert logout.status_code == 200
    assert logout.cookies['access_token']['max-age'] == 0


@pytest.mark.django_db
def test_demo_login_provisiona_usuario_y_emite_solo_token_de_acceso(
    tablas_legacy,
    settings,
):
    settings.DEMO_USER_PASSWORD = 'PruebaDemo-2026'
    settings.DEMO_USER_EMAIL = 'demo-test@example.test'

    response = APIClient().post('/api/core/demo-login/', {}, format='json')

    assert response.status_code == 200
    assert response.data['user']['rol'] == 'demo'
    assert response.data['access']
    assert 'refresh' not in response.data
    usuario = Usuarios.objects.get(nombre_usuario='demo')
    assert usuario.rol == 'demo'
    assert usuario.check_password('PruebaDemo-2026')

    segunda_respuesta = APIClient().post('/api/core/demo-login/', {}, format='json')
    assert segunda_respuesta.status_code == 200
    assert segunda_respuesta.data['user']['id_usuario'] == usuario.pk
    assert Usuarios.objects.filter(nombre_usuario='demo').count() == 1


@pytest.mark.django_db(transaction=True)
def test_demo_puede_leer_catalogos_estructurales(esquema_completo_legacy):
    periodo = PeriodosAcademicos.objects.create(
        codigo_periodo='2025-2026',
        nombre_periodo='2025-2026',
        fecha_inicio=date(2025, 9, 1),
        fecha_fin=date(2026, 7, 31),
        activo=True,
    )
    usuario_demo = crear_usuario('demo', 'demo')
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {token_demo(usuario_demo)}')

    response = client.get('/api/core/periodos/')

    assert response.status_code == 200
    assert response.json()[0]['id_periodo'] == periodo.pk
