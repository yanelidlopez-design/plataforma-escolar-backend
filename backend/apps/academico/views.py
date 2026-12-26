from collections import defaultdict
from datetime import date
import logging
import secrets
from types import SimpleNamespace

from rest_framework import viewsets, filters, status, permissions, exceptions
from rest_framework.generics import ListCreateAPIView, RetrieveUpdateDestroyAPIView
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.views import APIView
from rest_framework.response import Response
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi
from django.http import HttpResponse, FileResponse
from django.shortcuts import render
from django.conf import settings
from django.utils import timezone
from django.utils.text import get_valid_filename
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError, Prefetch, Q
from .models import (
    Alumnos, GruposAcademicos, Inscripciones, Calificaciones, Asistencias,
    PeriodoInscripcion, PeriodoCalificacion, CriterioEvaluacion,
    CriterioPeriodo, EvaluacionLapsoCriterio, AprendizajeAlcanzado,
    ConstanciaProsecucionFinal,
    ConfiguracionAsistenciaPublica,
    ConfiguracionInstitucional,
    Materia,
    CalificacionNumerica,
)
from .serializers import (
    AlumnosSerializer, GruposAcademicosSerializer,
    InscripcionesSerializer, CalificacionesSerializer, AsistenciasSerializer,
    AlumnoInscripcionSerializer,
    PeriodoInscripcionSerializer,
    PeriodoCalificacionSerializer,
    CargaMasivaCriteriosSerializer,
    ConstanciaProsecucionFinalSerializer,
    ConfiguracionInstitucionalSerializer,
    GrupoPublicoSerializer,
    AlumnoPublicoSerializer,
    RegistroAsistenciaInputSerializer,
    ConfiguracionAsistenciaPublicaSerializer,
    MateriaSerializer,
    CalificacionNumericaSerializer,
    CalificacionNumericaLoteSerializer,
)
from .permissions import EsProfesorOAdmin, EsAdministrador
from .decorators import validate_webhook_signature
from apps.core.authentication import URLTokenAuthentication, URLTokenAsistenciaAuthentication
from apps.core.mixins import TenantQuerysetMixin
from apps.core.throttling import PublicBatchThrottle, PublicFormThrottle
from .reports import (
    exportar_alumnos_excel, exportar_alumnos_pdf, exportar_alumnos_csv,
    exportar_inscripciones_excel, exportar_inscripciones_pdf, exportar_inscripciones_csv,
    exportar_asistencias_excel as generar_asistencias_excel,
    exportar_asistencias_pdf as generar_asistencias_pdf,
    exportar_asistencias_csv as generar_asistencias_csv,
    ALUMNOS_EXPORT_ENCABEZADOS, ALUMNOS_PDF_COLUMNAS,
    INSCRIPCIONES_EXPORT_ENCABEZADOS, INSCRIPCIONES_PDF_COLUMNAS,
    _crear_estilos_comprobante, _separar_documento, _texto_seguro, _tabla_clave_valor,
)
from .reports_boleta import (
    generar_excel_boleta_cualitativa,
    generar_pdf_boleta_cualitativa,
)
from .reports_docx import (
    generar_docx_boleta_cualitativa,
    generar_docx_boletas_lote,
)
from .services.inscripcion_service import generar_comprobante_inscripcion
from .services.webhook_service import procesar_alumno_webhook, procesar_inscripcion_webhook
from .services.asistencias_service import AsistenciasService
from .reports_estadistica import generar_estadistica_mensual_pdf
from .services.calificaciones_service import (
    CalificacionesService,
    CalificacionesServiceError,
    GrupoSinCriteriosError,
)
from .services.periodo_acceso_service import (
    PeriodoAccesoService,
    PeriodoCerradoError,
    TokenInvalidoError,
)
from .services.reportes_service import (
    ReportesService,
    AlumnoNoEncontradoError,
    ConstanciaNoEncontradaError,
    PeriodoNoEncontradoError,
    ReporteError,
)
from .tasks import encolar_exportacion, leer_estado_reporte, ruta_archivo_reporte
from apps.core.models import (
    ConfiguracionPlantel,
    GradosAcademicos,
    PeriodosAcademicos,
    Secciones,
)
from apps.core.serializers import GradosAcademicosSerializer, SeccionesSerializer
from apps.personal.models import Profesores

logger = logging.getLogger(__name__)


def _respuesta_reporte_encolado(modulo, formato, queryset):
    """Encola la generación del reporte en django-q2 y arma la respuesta 202."""
    reporte_id = encolar_exportacion(modulo, formato, queryset)
    return {
        'reporte_id': reporte_id,
        'estatus': 'Procesando',
        'url_estado': f'/api/academico/exports/{reporte_id}/',
        'url_descarga': f'/api/academico/exports/{reporte_id}/descarga/',
    }


class EstadisticasDashboardAPIView(APIView):
    permission_classes = [EsAdministrador]

    @staticmethod
    def _es_superadmin(user):
        rol = str(getattr(user, 'rol', '') or '').upper()
        return (
            rol == 'SUPERADMIN'
            or bool(getattr(user, 'is_superuser', False))
            or bool(getattr(user, 'es_superadmin', False))
        )

    @classmethod
    def _alcance_dashboard(cls, request):
        es_superadmin = cls._es_superadmin(request.user)
        institucion_param = request.query_params.get('institucion_id')
        if es_superadmin and institucion_param is None:
            return 'global', None

        if es_superadmin and institucion_param:
            try:
                return 'institucion', int(institucion_param)
            except (TypeError, ValueError):
                institucion_id = getattr(request.user, 'institucion_id', None)
                return ('institucion', institucion_id) if institucion_id is not None else ('ninguna', None)

        institucion_id = getattr(request.user, 'institucion_id', None)
        return ('institucion', institucion_id) if institucion_id is not None else ('ninguna', None)

    @staticmethod
    def _filtro_institucion(campo, institucion_id):
        if institucion_id is None:
            return Q()
        if institucion_id == 1:
            return Q(**{campo: 1}) | Q(**{f'{campo}__isnull': True})
        return Q(**{campo: institucion_id})

    def get(self, request):
        hoy = timezone.localdate()
        alcance, institucion_id = self._alcance_dashboard(request)

        alumnos = Alumnos.objects.all()
        personal = Profesores.objects.all()
        asistencias = Asistencias.objects.filter(fecha=hoy)
        inscripciones = Inscripciones.objects.filter(estado_inscripcion='Activa')

        if alcance == 'ninguna':
            alumnos = alumnos.none()
            personal = personal.none()
            asistencias = asistencias.none()
            inscripciones = inscripciones.none()
        elif alcance == 'institucion':
            alumnos = alumnos.filter(
                self._filtro_institucion('institucion_id', institucion_id)
            )
            personal = personal.filter(
                self._filtro_institucion('institucion_id', institucion_id)
            )
            asistencias = asistencias.filter(
                self._filtro_institucion('alumno__institucion_id', institucion_id)
            )
            inscripciones = inscripciones.filter(
                self._filtro_institucion('alumno__institucion_id', institucion_id)
            )

        return Response({
            'alumnos_registrados': alumnos.count(),
            'personal_registrado': personal.count(),
            'asistencias_hoy': asistencias.count(),
            'inscripciones_activas': inscripciones.count(),
        })


@swagger_auto_schema(tags=['Alumnos'])
class AlumnosViewSet(TenantQuerysetMixin, viewsets.ModelViewSet):
    queryset = Alumnos.objects.all().order_by(
        'primer_apellido',
        'primer_nombre',
        'id_alumno',
    )
    serializer_class = AlumnosSerializer
    permission_classes = [EsProfesorOAdmin]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['cedula_escolar', 'numero_documento_identidad', 'primer_nombre', 'primer_apellido']
    ordering_fields = ['primer_apellido', 'primer_nombre']
    filter_fields = ['grado', 'seccion', 'estado_inscripcion']
    tenant_lookup_field = 'institucion_id'

    # Encabezados únicos de las exportaciones (Excel/PDF/CSV).
    ALUMNOS_EXPORT_ENCABEZADOS = ALUMNOS_EXPORT_ENCABEZADOS

    # Subconjunto de columnas que se muestran en el PDF (datos principales).
    # El PDF con las 25 columnas resulta ilegible; aquí van las más relevantes.
    ALUMNOS_PDF_COLUMNAS = ALUMNOS_PDF_COLUMNAS

    def get_queryset(self):
        """Listado base de alumnos con filtros opcionales por grado y sección."""
        qs = super().get_queryset()

        # Filtros manuales (django-filter no instalado)
        grado_id = self.request.query_params.get('grado')
        seccion_id = self.request.query_params.get('seccion')
        estado = self.request.query_params.get('estado')

        if grado_id or seccion_id or estado:
        # Usar Inscripciones y GruposAcademicos para filtrar
            try:
                inscripciones = Inscripciones.objects.all()
                if grado_id:
                    # Acepta ID numérico o nombre de grado
                    if str(grado_id).isdigit():
                        inscripciones = inscripciones.filter(grupo__grado_id=int(grado_id))
                    else:
                        inscripciones = inscripciones.filter(grupo__grado__nombre_grado=str(grado_id))
                if seccion_id:
                    if str(seccion_id).isdigit():
                        inscripciones = inscripciones.filter(grupo__seccion_id=int(seccion_id))
                    else:
                        inscripciones = inscripciones.filter(grupo__seccion__nombre_seccion=str(seccion_id))
                if estado:
                    inscripciones = inscripciones.filter(estado_inscripcion=estado)
                alumno_ids = inscripciones.values_list('alumno_id', flat=True).distinct()
                qs = qs.filter(id_alumno__in=alumno_ids)
            except (ValueError, TypeError, OverflowError):
                qs = qs.none()

        # Optimización N+1: precarga de relaciones para serialización
        # select_related: FK directas (1:1 o N:1)
        # prefetch_related: relaciones inversas o M:N
        # NOTA: grado/sección NO son FK directas de Alumnos (consolidación de
        # estudiantes); se resuelven vía Inscripciones -> grupo (prefetch abajo).
        qs = qs.select_related(
            'id_direccion_residencia',
            'id_profesor_encargado'
        ).prefetch_related(
            'representantes_vinculados__representante',  # Para to_representation()
            Prefetch(
                'inscripciones',
                queryset=Inscripciones.objects.select_related(
                    'grupo__grado',
                    'grupo__seccion',
                    'grupo__profesor_director'
                ).filter(estado_inscripcion__in=['Activa', 'Graduado'])
            )  # Para get_grado_actual, get_seccion_actual, get_profesor_encargado, get_grupo_inscripcion_id
        )

        return qs

    def destroy(self, request, *args, **kwargs):
        """
        Eliminación en cascada: inscripciones -> calificaciones, asistencias y
        vínculos con representantes (alineado con las FKs legacy CASCADE).
        Si la BD lo impide, responde 409 con mensaje claro en vez de 500 con HTML.
        """
        try:
            return super().destroy(request, *args, **kwargs)
        except (ProtectedError, IntegrityError) as exc:
            logger.warning('No se pudo eliminar el alumno pk=%s: %s', kwargs.get('pk'), exc)
            return Response(
                {'detail': 'No se puede eliminar: el alumno tiene inscripciones o registros asociados.'},
                status=status.HTTP_409_CONFLICT,
            )

    @swagger_auto_schema(
        operation_description='Obtener historial de inscripciones de un alumno',
        responses={200: InscripcionesSerializer(many=True)}
    )
    @action(detail=True, methods=['get'])
    def historial_inscripciones(self, request, pk=None):
        alumno = self.get_object()
        inscripciones = Inscripciones.objects.filter(alumno=alumno).select_related('periodo', 'grupo_academico')
        serializer = InscripcionesSerializer(inscripciones, many=True)
        return Response(serializer.data)

    @swagger_auto_schema(
        operation_description='Obtener alumnos por sección',
        manual_parameters=[
            openapi.Parameter('token', openapi.IN_QUERY, description='Token de acceso del formulario de notas', type=openapi.TYPE_STRING, required=True),
            openapi.Parameter('grado', openapi.IN_QUERY, description='ID del grado', type=openapi.TYPE_INTEGER),
            openapi.Parameter('seccion', openapi.IN_QUERY, description='Nombre de la sección (ej. A, B, C, Única)', type=openapi.TYPE_STRING),
            openapi.Parameter('periodo', openapi.IN_QUERY, description='ID del período (opcional)', type=openapi.TYPE_INTEGER, required=False),
        ],
        responses={200: AlumnosSerializer(many=True), 401: 'Token inválido o expirado'}
    )
    @action(
        detail=False,
        methods=['get'],
        authentication_classes=[URLTokenAuthentication],
        permission_classes=[permissions.IsAuthenticated],
    )
    def por_seccion(self, request):
        """
        Obtener alumnos activos por grado y sección.
        Ejemplo: GET /api/academico/alumnos/por_seccion/?grado=1&seccion=A&periodo=1
        """
        grado_id = request.query_params.get('grado')
        seccion_nombre = request.query_params.get('seccion')
        periodo_id = request.query_params.get('periodo')

        if not grado_id or not seccion_nombre:
            return Response(
                {'error': 'Parámetros grado y seccion son requeridos'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Filtrar grupos por grado y sección (por nombre de sección, no por ID)
        grupos_query = GruposAcademicos.objects.filter(
            grado_id=grado_id,
            seccion__nombre_seccion__iexact=seccion_nombre
        )

        if periodo_id:
            grupos_query = grupos_query.filter(periodo_id=periodo_id)

        # Obtener inscripciones activas en esos grupos
        inscripciones = Inscripciones.objects.filter(
            grupo__in=grupos_query,
            estado_inscripcion='Activa'
        ).select_related('alumno')

        alumnos = [inscripcion.alumno for inscripcion in inscripciones]
        serializer = AlumnosSerializer(alumnos, many=True)
        return Response(serializer.data)


    @swagger_auto_schema(
        method='GET',
        operation_description='Exportar alumnos en formato Excel (.xlsx), respetando los filtros grado/seccion',
        tags=['Exportaciones Alumnos'],
        manual_parameters=[
            openapi.Parameter('grado', openapi.IN_QUERY, description='ID del grado (opcional)', type=openapi.TYPE_INTEGER),
            openapi.Parameter('seccion', openapi.IN_QUERY, description='ID de la sección (opcional)', type=openapi.TYPE_INTEGER),
            openapi.Parameter('estado', openapi.IN_QUERY, description='Estado de inscripción (opcional)', type=openapi.TYPE_STRING),
        ],
        responses={200: openapi.Response('Archivo Excel'), 400: openapi.Response('Solicitud inválida')}
    )

    @action(
        detail=False,
        methods=['get'],
        url_path='exportar-alumnos-excel',
        permission_classes=[permissions.IsAuthenticated, EsAdministrador],
    )
    def exportar_alumnos_excel(self, request):
        """Descargar directamente el Excel completo, aplicando los filtros."""
        qs = self.filter_queryset(self.get_queryset())

        if not qs.exists():
            return Response(
                {'detail': 'No hay alumnos que coincidan con los filtros especificados.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        return exportar_alumnos_excel(qs)

    @swagger_auto_schema(
        method='GET',
        operation_description='Exportar alumnos en formato PDF, respetando los filtros grado/seccion/estado',
        tags=['Exportaciones Alumnos'],
        manual_parameters=[
            openapi.Parameter('grado', openapi.IN_QUERY, description='ID del grado (opcional)', type=openapi.TYPE_INTEGER),
            openapi.Parameter('seccion', openapi.IN_QUERY, description='ID de la sección (opcional)', type=openapi.TYPE_INTEGER),
            openapi.Parameter('estado', openapi.IN_QUERY, description='Estado de inscripción (opcional)', type=openapi.TYPE_STRING),
        ],
        responses={200: openapi.Response('Archivo PDF'), 400: openapi.Response('Solicitud inválida')}
    )
    @action(
        detail=False,
        methods=['get'],
        url_path='exportar-alumnos-pdf',
        permission_classes=[permissions.IsAuthenticated, EsAdministrador],
    )
    def exportar_alumnos_pdf(self, request):
        """Descargar directamente el PDF de datos principales."""
        qs = self.filter_queryset(self.get_queryset())

        if not qs.exists():
            return Response(
                {'detail': 'No hay alumnos que coincidan con los filtros especificados.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        return exportar_alumnos_pdf(
            qs,
            grado_id=request.query_params.get('grado'),
            seccion_id=request.query_params.get('seccion'),
            estado=request.query_params.get('estado'),
        )

    @action(
        detail=False,
        methods=['get'],
        url_path='exportar-alumnos-csv',
        permission_classes=[permissions.IsAuthenticated, EsAdministrador],
    )
    def exportar_alumnos_csv(self, request):
        """Exportar a CSV los alumnos filtrados por grado/seccion/estado (get_queryset)."""
        qs = self.filter_queryset(self.get_queryset())

        if not qs.exists():
            return Response(
                {'detail': 'No hay alumnos que coincidan con los filtros especificados.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        response = exportar_alumnos_csv(qs)
        return response




    @swagger_auto_schema(
        method='GET',
        operation_description='Listar grados académicos',
        tags=['Grados'],
        responses={200: openapi.Response('Lista de grados')}
    )
    @action(detail=False, methods=['get'], url_path='grados')
    def list_grados(self, request):
        """Obtener la lista de grados disponibles."""
        qs = GradosAcademicos.objects.all()
        serializer = GradosAcademicosSerializer(qs, many=True)
        return Response(serializer.data)

    @swagger_auto_schema(
        method='GET',
        operation_description='Listar secciones',
        tags=['Secciones'],
        responses={200: openapi.Response('Lista de secciones')}
    )
    @action(detail=False, methods=['get'], url_path='secciones')
    def list_secciones(self, request):
        """Obtener la lista de secciones disponibles."""
        qs = Secciones.objects.all()
        serializer = SeccionesSerializer(qs, many=True)
        return Response(serializer.data)


@swagger_auto_schema(tags=['Grupos Académicos'])
class GruposAcademicosViewSet(TenantQuerysetMixin, viewsets.ModelViewSet):
    queryset = GruposAcademicos.objects.select_related(
        'periodo', 'grado', 'seccion', 'turno', 'profesor_director'
    ).order_by('grado__nombre_grado', 'seccion__nombre_seccion', 'id_grupo')
    serializer_class = GruposAcademicosSerializer
    permission_classes = [EsAdministrador]
    filterset_fields = ['periodo', 'grado', 'seccion', 'turno', 'profesor_director']
    tenant_lookup_field = 'institucion_id'

    @swagger_auto_schema(
        operation_description='Obtener alumnos activos en un grupo académico',
        responses={200: AlumnosSerializer(many=True)}
    )
    @action(detail=True, methods=['get'], url_path='alumnos-activos')
    def alumnos_activos(self, request, pk=None):
        grupo_academico = self.get_object()
        inscripciones = Inscripciones.objects.filter(
            grupo=grupo_academico,
            estado_inscripcion='Activa'
        ).select_related(
            'alumno__id_direccion_residencia',
            'alumno__id_profesor_encargado'
        ).prefetch_related(
            'alumno__representantes_vinculados__representante',
            # grado/sección del alumno se resuelven vía inscripción (consolidación)
            Prefetch(
                'alumno__inscripciones',
                queryset=Inscripciones.objects.select_related(
                    'grupo__grado', 'grupo__seccion'
                ).filter(estado_inscripcion__in=['Activa', 'Graduado'])
            ),
        )
        alumnos = [registro.alumno for registro in inscripciones]
        serializer = AlumnosSerializer(alumnos, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)



@swagger_auto_schema(tags=['Inscripciones'])
class InscripcionesViewSet(TenantQuerysetMixin, viewsets.ModelViewSet):
    queryset = Inscripciones.objects.select_related(
        'alumno', 'grupo', 'grupo__periodo', 'grupo__grado', 'grupo__seccion', 'grupo__turno'
    )
    serializer_class = InscripcionesSerializer
    permission_classes = [EsProfesorOAdmin]
    filterset_fields = ['estado_inscripcion', 'alumno', 'grupo']
    search_fields = ['alumno__primer_nombre', 'alumno__primer_apellido', 'alumno__cedula_escolar']
    tenant_lookup_field = 'alumno__institucion_id'

    # Cabeceras comunes de las exportaciones (Excel/PDF/CSV).
    EXPORT_ENCABEZADOS = INSCRIPCIONES_EXPORT_ENCABEZADOS

    # Subconjunto de columnas que se muestran en el PDF (datos principales).
    PDF_COLUMNAS = INSCRIPCIONES_PDF_COLUMNAS

    def get_queryset(self):
        """Filtrado manual (django-filter NO está disponible en el proyecto):
        GET /api/academico/inscripciones/?grado=<id|nombre>&seccion=<id|nombre>
                                &estado_inscripcion=<estado>&search=<texto>
        Valores vacíos = "Todos" (sin filtro)."""
        qs = super().get_queryset()
        params = self.request.query_params

        grado = (params.get('grado') or '').strip()
        if grado:
            if grado.isdigit():
                qs = qs.filter(grupo__grado_id=int(grado))
            else:
                qs = qs.filter(grupo__grado__nombre_grado=grado)

        seccion = (params.get('seccion') or '').strip()
        if seccion:
            if seccion.isdigit():
                qs = qs.filter(grupo__seccion_id=int(seccion))
            else:
                qs = qs.filter(grupo__seccion__nombre_seccion=seccion)

        estado = (params.get('estado_inscripcion') or '').strip()
        if estado:
            qs = qs.filter(estado_inscripcion=estado)

        search = (params.get('search') or '').strip()
        if search:
            qs = qs.filter(
                alumno__primer_nombre__icontains=search
            ) | qs.filter(
                alumno__primer_apellido__icontains=search
            ) | qs.filter(
                alumno__cedula_escolar__icontains=search
            )

        # Optimización N+1: precarga de relaciones anidadas para serializadores
        # alumno_detalle necesita: alumno con direccion y profesor_encargado
        # (grado/sección del alumno se resuelven vía inscripción -> grupo)
        # grupo_academico_detalle necesita: grupo con periodo, grado, seccion, turno, profesor_director
        qs = qs.select_related(
            'alumno__id_direccion_residencia',
            'alumno__id_profesor_encargado',
            'grupo__periodo',
            'grupo__grado',
            'grupo__seccion',
            'grupo__turno',
            'grupo__profesor_director'
        ).prefetch_related(
            'alumno__representantes_vinculados__representante'
        )

        return qs



    @action(
        detail=False,
        methods=['get'],
        url_path='exportar-inscripciones-excel',
        permission_classes=[permissions.IsAuthenticated, EsAdministrador],
    )
    def exportar_inscripciones_excel(self, request):
        """Encolar exportación asíncrona a Excel de inscripciones (responde 202)."""
        qs = self.get_queryset()

        if not qs.exists():
            return Response(
                {'error': 'No hay inscripciones que coincidan con los filtros especificados'},
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            _respuesta_reporte_encolado('inscripciones', 'excel', qs),
            status=status.HTTP_202_ACCEPTED
        )

    @action(
        detail=False,
        methods=['get'],
        url_path='exportar-inscripciones-pdf',
        permission_classes=[permissions.IsAuthenticated, EsAdministrador],
    )
    def exportar_inscripciones_pdf(self, request):
        """Encolar exportación asíncrona a PDF de inscripciones (responde 202)."""
        qs = self.get_queryset()

        if not qs.exists():
            return Response(
                {'error': 'No hay inscripciones que coincidan con los filtros especificados'},
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            _respuesta_reporte_encolado('inscripciones', 'pdf', qs),
            status=status.HTTP_202_ACCEPTED
        )

    @action(
        detail=False,
        methods=['get'],
        url_path='exportar-inscripciones-csv',
        permission_classes=[permissions.IsAuthenticated, EsAdministrador],
    )
    def exportar_inscripciones_csv(self, request):
        """Exportar a CSV las inscripciones filtradas (grado/seccion/estado/search)."""
        qs = self.get_queryset()

        if not qs.exists():
            return Response(
                {'error': 'No hay inscripciones que coincidan con los filtros especificados'},
                status=status.HTTP_400_BAD_REQUEST
            )

        response = exportar_inscripciones_csv(qs)
        return response


@swagger_auto_schema(tags=['Calificaciones'])
class EvaluacionesCualitativasAdminAPIView(APIView):
    permission_classes = [EsAdministrador]

    def _contexto_grupo(self, periodo_id, grado_id, seccion_id):
        try:
            periodo_id = int(periodo_id)
            grado_id = int(grado_id)
            seccion_id = int(seccion_id)
        except (ValueError, TypeError):
            return None, None, Response(
                {'detail': 'Período, grado y sección deben ser identificadores numéricos.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            periodo = PeriodoCalificacion.objects.get(pk=periodo_id)
        except PeriodoCalificacion.DoesNotExist:
            return None, None, Response(
                {'detail': 'El período de calificación no existe.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        grupo = (
            GruposAcademicos.objects
            .select_related('nivel', 'grado__id_nivel')
            .filter(
                grado_id=grado_id,
                seccion_id=seccion_id,
                periodo__activo=True,
            )
            .order_by('-periodo__fecha_inicio', 'id_grupo')
            .first()
        )
        if grupo is None:
            return periodo, None, Response(
                {'detail': 'No existe un grupo activo para el grado y la sección seleccionados.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        return periodo, grupo, None

    @staticmethod
    def _nivel_grupo(grupo):
        nivel = grupo.nivel or grupo.grado.id_nivel
        nombre = (nivel.nombre_nivel or '').strip().lower()
        return 'INICIAL' if 'inicial' in nombre or 'preescolar' in nombre else 'PRIMARIA'

    def get(self, request):
        periodo_id = request.query_params.get('id_periodo')
        grado_id = request.query_params.get('id_grado')
        seccion_id = request.query_params.get('id_seccion')
        if not all((periodo_id, grado_id, seccion_id)):
            return Response(
                {'detail': 'Debe indicar período, grado y sección.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        periodo, grupo, error = self._contexto_grupo(periodo_id, grado_id, seccion_id)
        if error:
            return error

        criterios = list(
            CriterioEvaluacion.objects
            .filter(grupo=grupo, periodos_configurados__periodo=periodo)
            .distinct()
            .order_by('materia_nombre', 'id')
            .values('id', 'materia_nombre', 'descripcion_criterio')
        )
        inscripciones = list(
            Inscripciones.objects
            .filter(grupo=grupo, estado_inscripcion='Activa')
            .select_related('alumno')
            .order_by('alumno__primer_apellido', 'alumno__primer_nombre')
        )
        evaluaciones = EvaluacionLapsoCriterio.objects.filter(
            periodo=periodo,
            criterio__grupo=grupo,
            alumno_id__in=[inscripcion.alumno_id for inscripcion in inscripciones],
        ).values('alumno_id', 'criterio_id', 'indicador', 'sugerencias')
        evaluaciones_por_alumno = {}
        for evaluacion in evaluaciones:
            evaluaciones_por_alumno.setdefault(evaluacion['alumno_id'], []).append({
                'id_criterio': evaluacion['criterio_id'],
                'indicador': evaluacion['indicador'],
                'sugerencias': evaluacion['sugerencias'],
            })

        return Response({
            'id_grupo_academico': grupo.id_grupo,
            'nivel_educativo': self._nivel_grupo(grupo),
            'criterios': criterios,
            'alumnos': [
                {
                    'id_alumno': inscripcion.alumno_id,
                    'primer_nombre': inscripcion.alumno.primer_nombre,
                    'segundo_nombre': inscripcion.alumno.segundo_nombre,
                    'primer_apellido': inscripcion.alumno.primer_apellido,
                    'segundo_apellido': inscripcion.alumno.segundo_apellido,
                    'cedula_escolar': inscripcion.alumno.cedula_escolar,
                    'evaluaciones': evaluaciones_por_alumno.get(inscripcion.alumno_id, []),
                }
                for inscripcion in inscripciones
            ],
        })

    def post(self, request):
        periodo_id = request.data.get('id_periodo')
        grado_id = request.data.get('id_grado')
        seccion_id = request.data.get('id_seccion')
        if not all((periodo_id, grado_id, seccion_id)):
            return Response(
                {'detail': 'Debe indicar período, grado y sección.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        periodo, grupo, error = self._contexto_grupo(periodo_id, grado_id, seccion_id)
        if error:
            return error

        serializer = CargaMasivaCriteriosSerializer(data={
            'id_grupo_academico': grupo.id_grupo,
            'nivel_educativo': self._nivel_grupo(grupo),
            'alumnos_evaluaciones': request.data.get('alumnos_evaluaciones', []),
        })
        if not serializer.is_valid():
            return Response(
                {'detail': 'Los datos de calificación no son válidos.', 'errors': serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        alumnos_permitidos = set(
            Inscripciones.objects.filter(
                grupo=grupo,
                estado_inscripcion='Activa',
            ).values_list('alumno_id', flat=True)
        )
        criterios_permitidos = set(
            CriterioEvaluacion.objects.filter(
                grupo=grupo,
                periodos_configurados__periodo=periodo,
            ).values_list('id', flat=True)
        )
        for alumno_data in serializer.validated_data['alumnos_evaluaciones']:
            if alumno_data['id_alumno'] not in alumnos_permitidos:
                return Response(
                    {'detail': 'La lista contiene un alumno que no pertenece a la sección activa.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            for evaluacion in alumno_data['evaluaciones']:
                if evaluacion['id_criterio'] not in criterios_permitidos:
                    return Response(
                        {'detail': 'La lista contiene un criterio que no pertenece a la sección seleccionada.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

        try:
            resumen = serializer.guardar_lote_criterios(periodo_objeto=periodo)
        except (ValidationError, exceptions.ValidationError) as exc:
            detalle = getattr(exc, 'message_dict', None)
            if detalle is None:
                detalle = getattr(exc, 'detail', getattr(exc, 'messages', str(exc)))
            return Response(
                {'detail': 'No se pudieron guardar las calificaciones.', 'errors': detalle},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({'success': True, **resumen}, status=status.HTTP_200_OK)


class CriteriosEvaluacionAdminAPIView(EvaluacionesCualitativasAdminAPIView):
    def post(self, request):
        periodo, grupo, error = self._contexto_grupo(
            request.data.get('id_periodo'),
            request.data.get('id_grado'),
            request.data.get('id_seccion'),
        )
        if error:
            return error

        materia = request.data.get('materia_nombre', '')
        descripcion = request.data.get('descripcion_criterio')
        if not isinstance(materia, str) or not isinstance(descripcion, str):
            return Response(
                {'detail': 'La descripción del criterio debe ser texto.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        materia = materia.strip()
        descripcion = descripcion.strip()
        if not descripcion:
            return Response(
                {'detail': 'La descripción del criterio es obligatoria.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if len(materia) > 100 or len(descripcion) > 255:
            return Response(
                {'detail': 'La descripción admite hasta 255 caracteres.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        criterio, _ = CriterioEvaluacion.objects.get_or_create(
            grupo=grupo,
            descripcion_criterio=descripcion,
            defaults={'materia_nombre': materia},
        )
        _, asignado = CriterioPeriodo.objects.get_or_create(
            criterio=criterio,
            periodo=periodo,
        )
        return Response(
            {
                'id': criterio.id,
                'materia_nombre': criterio.materia_nombre,
                'descripcion_criterio': criterio.descripcion_criterio,
            },
            status=status.HTTP_201_CREATED if asignado else status.HTTP_200_OK,
        )

    def delete(self, request):
        periodo, grupo, error = self._contexto_grupo(
            request.query_params.get('id_periodo'),
            request.query_params.get('id_grado'),
            request.query_params.get('id_seccion'),
        )
        if error:
            return error
        try:
            criterio_id = int(request.query_params.get('id_criterio'))
        except (TypeError, ValueError):
            return Response(
                {'detail': 'Debe indicar un criterio válido.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        asignacion = CriterioPeriodo.objects.filter(
            criterio_id=criterio_id,
            criterio__grupo=grupo,
            periodo=periodo,
        ).first()
        if asignacion is None:
            return Response(
                {'detail': 'El criterio no está asignado a esta sección y período.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        tiene_evaluaciones = EvaluacionLapsoCriterio.objects.filter(
            criterio_id=criterio_id, periodo=periodo,
        ).exists() or AprendizajeAlcanzado.objects.filter(
            criterio_id=criterio_id, periodo=periodo,
        ).exists()
        if tiene_evaluaciones:
            return Response(
                {'detail': 'No se puede retirar un criterio que ya tiene calificaciones guardadas en este período.'},
                status=status.HTTP_409_CONFLICT,
            )

        asignacion.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@swagger_auto_schema(tags=['Calificaciones'])
class CalificacionesViewSet(TenantQuerysetMixin, viewsets.ModelViewSet):
    queryset = Calificaciones.objects.select_related('inscripcion__alumno', 'profesor')
    serializer_class = CalificacionesSerializer
    permission_classes = [EsProfesorOAdmin]
    filterset_fields = ['inscripcion', 'id_profesor', 'calificacion']
    search_fields = ['inscripcion__alumno__primer_nombre', 'inscripcion__alumno__primer_apellido']
    tenant_lookup_field = 'inscripcion__alumno__institucion_id'

    @swagger_auto_schema(
        operation_description='Obtener calificaciones por alumno',
        manual_parameters=[
            openapi.Parameter('alumno_id', openapi.IN_QUERY, description='ID del alumno', type=openapi.TYPE_INTEGER)
        ],
        responses={200: CalificacionesSerializer(many=True)}
    )
    @action(detail=False, methods=['get'])
    def por_alumno(self, request):
        alumno_id = request.query_params.get('alumno_id')
        if not alumno_id:
            return Response({'error': 'Parámetro alumno_id es requerido'}, status=status.HTTP_400_BAD_REQUEST)

        calificaciones = Calificaciones.objects.filter(inscripcion__alumno_id=alumno_id)
        serializer = self.get_serializer(calificaciones, many=True)
        return Response(serializer.data)

@swagger_auto_schema(tags=['Asistencias'])
class AsistenciasViewSet(TenantQuerysetMixin, viewsets.ModelViewSet):
    queryset = Asistencias.objects.select_related('alumno', 'grupo', 'grupo__grado', 'grupo__seccion', 'profesor_registro')
    serializer_class = AsistenciasSerializer
    permission_classes = [EsProfesorOAdmin]
    filterset_fields = ['fecha', 'alumno', 'grupo', 'estado']
    search_fields = ['alumno__primer_nombre', 'alumno__primer_apellido', 'alumno__cedula_escolar']
    pagination_class = None
    tenant_lookup_field = 'alumno__institucion_id'

    def get_queryset(self):
        """
        Filtrado manual por query params (django-filter NO está disponible; restricción del proyecto):
        GET /api/academico/asistencias/?fecha=YYYY-MM-DD&grupo=<id>&estado=P&alumno=<id>

        - Al filtrar por grupo/fecha se retorna el listado completo en un solo paso
          (los grupos tardan 35-40 alumnos, sin necesidad de páginas).
        - El saneo de valores inválidos (fecha, enteros, estado) y el
          select_related sin N+1 los aplica AsistenciasService.
        """
        params = self.request.query_params
        return AsistenciasService.obtener_queryset_filtrado(
            grupo_id=params.get('grupo'),
            alumno_id=params.get('alumno'),
            fecha=params.get('fecha'),
            estado=params.get('estado'),
        )


    @swagger_auto_schema(
        operation_description='Obtener estadísticas de asistencia por grupo',
        manual_parameters=[
            openapi.Parameter('grupo_id', openapi.IN_QUERY, description='ID del grupo', type=openapi.TYPE_INTEGER),
            openapi.Parameter('fecha_inicio', openapi.IN_QUERY, description='Fecha inicio (YYYY-MM-DD)', type=openapi.TYPE_STRING),
            openapi.Parameter('fecha_fin', openapi.IN_QUERY, description='Fecha fin (YYYY-MM-DD)', type=openapi.TYPE_STRING),
        ],
        responses={200: openapi.Response('Estadísticas de asistencia')}
    )
    @action(detail=False, methods=['get'])
    def estadisticas(self, request):
        """
        Obtiene estadísticas de asistencia para un grupo en un rango de fechas.
        Retorna: total_dias, presentes, ausentes, justificados, porcentaje_asistencia
        """
        grupo_id = request.query_params.get('grupo_id')
        fecha_inicio = request.query_params.get('fecha_inicio')
        fecha_fin = request.query_params.get('fecha_fin')

        if not grupo_id:
            return Response({'error': 'Parámetro grupo_id es requerido'}, status=status.HTTP_400_BAD_REQUEST)

        # 1 solo SQL: filtrado + agregación
        queryset = AsistenciasService.obtener_queryset_filtrado(
            grupo_id=grupo_id,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
        )
        estadisticas = AsistenciasService.calcular_estadisticas_asistencia(queryset)

        if estadisticas['total_dias'] == 0:
            return Response({
                'mensaje': 'No hay registros de asistencia para este grupo en el rango de fechas',
                'estadisticas': estadisticas,
            })

        return Response({
            'grupo_id': grupo_id,
            'fecha_inicio': fecha_inicio,
            'fecha_fin': fecha_fin,
            'estadisticas': estadisticas,
        })

    @swagger_auto_schema(
        operation_description='Obtener estadísticas de asistencia por alumno',
        manual_parameters=[
            openapi.Parameter('alumno_id', openapi.IN_QUERY, description='ID del alumno', type=openapi.TYPE_INTEGER),
            openapi.Parameter('fecha_inicio', openapi.IN_QUERY, description='Fecha inicio (YYYY-MM-DD)', type=openapi.TYPE_STRING),
            openapi.Parameter('fecha_fin', openapi.IN_QUERY, description='Fecha fin (YYYY-MM-DD)', type=openapi.TYPE_STRING),
        ],
        responses={200: openapi.Response('Estadísticas de asistencia por alumno')}
    )
    @action(detail=False, methods=['get'])
    def estadisticas_alumno(self, request):
        alumno_id = request.query_params.get('alumno_id')
        fecha_inicio = request.query_params.get('fecha_inicio')
        fecha_fin = request.query_params.get('fecha_fin')

        if not alumno_id:
            return Response({'error': 'Parámetro alumno_id es requerido'}, status=status.HTTP_400_BAD_REQUEST)

        # 1 solo SQL: filtrado + agregación
        queryset = AsistenciasService.obtener_queryset_filtrado(
            alumno_id=alumno_id,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
        )
        estadisticas = AsistenciasService.calcular_estadisticas_asistencia(queryset)

        if estadisticas['total_dias'] == 0:
            return Response({
                'mensaje': 'No hay registros de asistencia para este alumno',
                'estadisticas': estadisticas,
            })

        return Response({
            'alumno_id': alumno_id,
            'fecha_inicio': fecha_inicio,
            'fecha_fin': fecha_fin,
            'estadisticas': estadisticas,
        })

    @swagger_auto_schema(
        operation_description='Obtener estadísticas generales del plantel',
        manual_parameters=[
            openapi.Parameter('fecha_inicio', openapi.IN_QUERY, description='Fecha inicio (YYYY-MM-DD)', type=openapi.TYPE_STRING),
            openapi.Parameter('fecha_fin', openapi.IN_QUERY, description='Fecha fin (YYYY-MM-DD)', type=openapi.TYPE_STRING),
        ],
        responses={200: openapi.Response('Estadísticas generales del plantel')}
    )
    @action(detail=False, methods=['get'])
    def estadisticas_plantel(self, request):
        """Obtiene estadísticas generales del plantel escolar."""
        fecha_inicio = request.query_params.get('fecha_inicio')
        fecha_fin = request.query_params.get('fecha_fin')

        # Estadísticas de alumnos
        total_alumnos = Alumnos.objects.count()

        # Estadísticas de grupos
        total_grupos = GruposAcademicos.objects.count()

        # Estadísticas de inscripciones
        total_inscripciones = Inscripciones.objects.count()
        inscripciones_activas = Inscripciones.objects.filter(estado_inscripcion='Activa').count()

        # Si hay rango de fechas, calcular estadísticas de asistencia
        if fecha_inicio and fecha_fin:
            from datetime import datetime
            try:
                inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d')
                fin = datetime.strptime(fecha_fin, '%Y-%m-%d')
                queryset = AsistenciasService.obtener_queryset_filtrado(
                    fecha_inicio=fecha_inicio,
                    fecha_fin=fecha_fin,
                )
                if queryset.exists():
                    estadisticas_asistencia = AsistenciasService.calcular_estadisticas_asistencia(queryset)
                    estadisticas = {
                        'total_dias': estadisticas_asistencia['total_dias'],
                        'presentes': estadisticas_asistencia['presentes'],
                        'ausentes': estadisticas_asistencia['ausentes'],
                        'justificados': estadisticas_asistencia['justificados'],
                        'porcentaje_asistencia': estadisticas_asistencia['porcentaje_asistencia'],
                    }
                else:
                    estadisticas = {
                        'total_dias': 0,
                        'presentes': 0,
                        'ausentes': 0,
                        'justificados': 0,
                        'porcentaje_asistencia': 0,
                    }
            except Exception:
                estadisticas = {
                    'total_dias': 0,
                    'presentes': 0,
                    'ausentes': 0,
                    'justificados': 0,
                    'porcentaje_asistencia': 0,
                }
        else:
            estadisticas = {
                'total_dias': 0,
                'presentes': 0,
                'ausentes': 0,
                'justificados': 0,
                'porcentaje_asistencia': 0,
            }

        return Response({
            'total_alumnos': total_alumnos,
            'total_grupos': total_grupos,
            'total_inscripciones': total_inscripciones,
            'inscripciones_activas': inscripciones_activas,
            'fecha_inicio': fecha_inicio,
            'fecha_fin': fecha_fin,
            'estadisticas_asistencia': estadisticas,
        })

@swagger_auto_schema(
    method='GET',
    operation_description='Exportar asistencias en formato CSV',
    tags=['Exportaciones Asistencias'],
    manual_parameters=[
        openapi.Parameter('grupo_id', openapi.IN_QUERY, description='ID del grupo (opcional)', type=openapi.TYPE_INTEGER, required=False),
        openapi.Parameter('fecha_inicio', openapi.IN_QUERY, description='Fecha inicio (YYYY-MM-DD)', type=openapi.TYPE_STRING, required=False),
        openapi.Parameter('fecha_fin', openapi.IN_QUERY, description='Fecha fin (YYYY-MM-DD)', type=openapi.TYPE_STRING, required=False),
    ],
    responses={200: openapi.Response('Archivo CSV')}
)
@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated, EsAdministrador])
def exportar_asistencias_csv(request):
    queryset = AsistenciasService.obtener_queryset_filtrado(
        grupo_id=request.query_params.get('grupo_id'),
        fecha_inicio=request.query_params.get('fecha_inicio'),
        fecha_fin=request.query_params.get('fecha_fin'),
    )
    return generar_asistencias_csv(queryset)

@swagger_auto_schema(
    method='GET',
    operation_description='Exportar asistencias en formato Excel',
    tags=['Exportaciones Asistencias'],
    manual_parameters=[
        openapi.Parameter('grupo_id', openapi.IN_QUERY, description='ID del grupo (opcional)', type=openapi.TYPE_INTEGER, required=False),
        openapi.Parameter('fecha_inicio', openapi.IN_QUERY, description='Fecha inicio (YYYY-MM-DD)', type=openapi.TYPE_STRING, required=False),
        openapi.Parameter('fecha_fin', openapi.IN_QUERY, description='Fecha fin (YYYY-MM-DD)', type=openapi.TYPE_STRING, required=False),
    ],
    responses={200: openapi.Response('Archivo Excel')}
)
@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated, EsAdministrador])
def exportar_asistencias_excel(request):
    queryset = AsistenciasService.obtener_queryset_filtrado(
        grupo_id=request.query_params.get('grupo_id'),
        fecha_inicio=request.query_params.get('fecha_inicio'),
        fecha_fin=request.query_params.get('fecha_fin'),
    )
    return generar_asistencias_excel(queryset)

@swagger_auto_schema(
    method='GET',
    operation_description='Exportar asistencias en formato PDF',
    tags=['Exportaciones Asistencias'],
    manual_parameters=[
        openapi.Parameter('grupo_id', openapi.IN_QUERY, description='ID del grupo (opcional)', type=openapi.TYPE_INTEGER, required=False),
        openapi.Parameter('fecha_inicio', openapi.IN_QUERY, description='Fecha inicio (YYYY-MM-DD)', type=openapi.TYPE_STRING, required=False),
        openapi.Parameter('fecha_fin', openapi.IN_QUERY, description='Fecha fin (YYYY-MM-DD)', type=openapi.TYPE_STRING, required=False),
    ],
    responses={200: openapi.Response('Archivo PDF')}
)
@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated, EsAdministrador])
def exportar_asistencias_pdf(request):
    fecha_inicio = request.query_params.get('fecha_inicio')
    fecha_fin = request.query_params.get('fecha_fin')
    queryset = AsistenciasService.obtener_queryset_filtrado(
        grupo_id=request.query_params.get('grupo_id'),
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
    )
    return generar_asistencias_pdf(queryset, fecha_inicio, fecha_fin)


@swagger_auto_schema(
    method='GET',
    operation_description='Generar el resumen estadístico de asistencia del día 26 del mes anterior al día 25 del mes seleccionado',
    tags=['Exportaciones Asistencias'],
    manual_parameters=[
        openapi.Parameter('grupo_id', openapi.IN_QUERY, description='Grupo académico', type=openapi.TYPE_INTEGER, required=True),
        openapi.Parameter('year', openapi.IN_QUERY, description='Año del reporte', type=openapi.TYPE_INTEGER, required=True),
        openapi.Parameter('month', openapi.IN_QUERY, description='Mes del reporte (1-12)', type=openapi.TYPE_INTEGER, required=True),
    ],
    responses={200: openapi.Response('Resumen estadístico mensual PDF')},
)
@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated, EsAdministrador])
def exportar_estadistica_mensual_pdf(request):
    try:
        grupo_id = int(request.query_params.get('grupo_id'))
        año = int(request.query_params.get('year'))
        mes = int(request.query_params.get('month'))
        date(año, mes, 1)
    except (TypeError, ValueError):
        return Response(
            {'detail': 'grupo_id, year y month son obligatorios; month debe estar entre 1 y 12.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not GruposAcademicos.objects.filter(id_grupo=grupo_id).exists():
        return Response({'detail': 'El grupo seleccionado no existe.'}, status=status.HTTP_404_NOT_FOUND)

    return generar_estadistica_mensual_pdf(grupo_id, año, mes)

@swagger_auto_schema(
    method='GET',
    operation_description='Generar comprobante de inscripción en PDF',
    tags=['Inscripciones'],
    responses={200: openapi.Response('Archivo PDF'), 404: openapi.Response('Inscripción no encontrada')}
)
@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated, EsAdministrador])
def generar_comprobante_inscripcion_pdf(request, inscripcion_id):
    """
    Genera el comprobante de inscripción en PDF de un alumno.
    Incluye datos del plantel, datos personales, tallas de uniforme, datos médicos,
    grupo académico asignado y datos de la inscripción.
    Ejemplo: GET /api/academico/inscripciones/{id}/pdf/
    """
    response = generar_comprobante_inscripcion(inscripcion_id)

    if response is None:
        return Response({'error': 'Inscripción no encontrada'}, status=status.HTTP_404_NOT_FOUND)

    return response


@swagger_auto_schema(
    method='POST',
    operation_description='Webhook para recibir datos de Google Forms',
    tags=['Webhook'],
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'primer_nombre': openapi.Schema(type=openapi.TYPE_STRING),
            'segundo_nombre': openapi.Schema(type=openapi.TYPE_STRING),
            'primer_apellido': openapi.Schema(type=openapi.TYPE_STRING),
            'segundo_apellido': openapi.Schema(type=openapi.TYPE_STRING),
            'tipo_documento_identidad': openapi.Schema(type=openapi.TYPE_STRING),
            'numero_documento_identidad': openapi.Schema(type=openapi.TYPE_STRING),
            'cedula_escolar': openapi.Schema(type=openapi.TYPE_STRING),
            'fecha_nacimiento': openapi.Schema(type=openapi.TYPE_STRING, format='date'),
            'genero': openapi.Schema(type=openapi.TYPE_STRING),
            'nacionalidad': openapi.Schema(type=openapi.TYPE_STRING),
            'lugar_nacimiento': openapi.Schema(type=openapi.TYPE_STRING),
            'grupo_sanguineo': openapi.Schema(type=openapi.TYPE_STRING),
            'peso_kg': openapi.Schema(type=openapi.TYPE_NUMBER),
            'talla_cm': openapi.Schema(type=openapi.TYPE_NUMBER),
            'talla_camisa': openapi.Schema(type=openapi.TYPE_STRING),
            'talla_pantalon': openapi.Schema(type=openapi.TYPE_STRING),
            'talla_zapato': openapi.Schema(type=openapi.TYPE_STRING),
            'alergico_a': openapi.Schema(type=openapi.TYPE_STRING),
            'tratamiento_medico': openapi.Schema(type=openapi.TYPE_STRING),
            'condicion_fisica': openapi.Schema(type=openapi.TYPE_STRING),
            'discapacidad': openapi.Schema(type=openapi.TYPE_BOOLEAN),
            'tipo_discapacidad': openapi.Schema(type=openapi.TYPE_STRING),
            'id_grupo': openapi.Schema(type=openapi.TYPE_INTEGER),
            'monto_pago': openapi.Schema(type=openapi.TYPE_NUMBER),
            'referencia_bancaria': openapi.Schema(type=openapi.TYPE_STRING),
            'carnet_patria_codigo': openapi.Schema(type=openapi.TYPE_STRING),
            'carnet_patria_serial': openapi.Schema(type=openapi.TYPE_STRING),
            'numero_cuenta': openapi.Schema(type=openapi.TYPE_STRING),
            'tipo_cuenta': openapi.Schema(type=openapi.TYPE_STRING),
            'banco': openapi.Schema(type=openapi.TYPE_STRING),
            'entidad_federal_nacimiento': openapi.Schema(type=openapi.TYPE_STRING),
            'municipio_nacimiento': openapi.Schema(type=openapi.TYPE_STRING),
            'parroquia_nacimiento': openapi.Schema(type=openapi.TYPE_STRING),
            'apoyo_escolar': openapi.Schema(type=openapi.TYPE_BOOLEAN),
            'vacunas_completas': openapi.Schema(type=openapi.TYPE_BOOLEAN),
            'estado_civil_padres': openapi.Schema(type=openapi.TYPE_STRING),
            'tipo_vivienda': openapi.Schema(type=openapi.TYPE_STRING),
            'profesion_madre': openapi.Schema(type=openapi.TYPE_STRING),
            'profesion_padre': openapi.Schema(type=openapi.TYPE_STRING),
            'numero_hermanos': openapi.Schema(type=openapi.TYPE_INTEGER),
            'numero_en_el_planter': openapi.Schema(type=openapi.TYPE_INTEGER),
            'ingreso_familiar': openapi.Schema(type=openapi.TYPE_NUMBER),
            'observaciones': openapi.Schema(type=openapi.TYPE_STRING),
            'profesor_encargado': openapi.Schema(
                type=openapi.TYPE_STRING,
                description='Cédula o nombre completo del docente guía (se resuelve contra personal.Profesores)',
            ),
            'parentesco': openapi.Schema(
                type=openapi.TYPE_STRING,
                description='Parentesco del representante legal con el alumno',
            ),
            'representante': openapi.Schema(
                type=openapi.TYPE_OBJECT,
                description='Representante legal (requiere cedula, nombre y telefono para vincularlo)',
                properties={
                    'cedula': openapi.Schema(type=openapi.TYPE_STRING),
                    'nombre': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Nombre completo (se expande a primer_nombre/primer_apellido)',
                    ),
                    'telefono': openapi.Schema(type=openapi.TYPE_STRING),
                    'telefono_secundario': openapi.Schema(type=openapi.TYPE_STRING),
                    'email': openapi.Schema(type=openapi.TYPE_STRING),
                    'carnet_patria': openapi.Schema(type=openapi.TYPE_STRING),
                    'ocupacion': openapi.Schema(type=openapi.TYPE_STRING),
                },
            ),
            'direccion': openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'calle': openapi.Schema(type=openapi.TYPE_STRING),
                    'ciudad': openapi.Schema(type=openapi.TYPE_STRING),
                    'estado': openapi.Schema(type=openapi.TYPE_STRING),
                    'referencia': openapi.Schema(type=openapi.TYPE_STRING),
                },
            ),
        },
        required=['primer_nombre', 'primer_apellido', 'numero_documento_identidad', 'cedula_escolar', 'fecha_nacimiento']
    ),
    responses={201: openapi.Response('Alumno creado exitosamente'), 400: openapi.Response('Error de validación')}
)
@api_view(['POST'])
@permission_classes([permissions.AllowAny])
@validate_webhook_signature
def webhook_google_forms(request):
    """
    Webhook para recibir datos de Google Forms/Google Apps Script.
    Crea automáticamente un alumno y opcionalmente su inscripción.
    Protected by validate_webhook_signature decorator.
    """
    try:
        data = request.data

        # Procesar creación de alumno
        alumno, error = procesar_alumno_webhook(data)
        if error:
            return Response({'error': error}, status=status.HTTP_400_BAD_REQUEST)

        # Procesar inscripción si se incluye id_grupo
        inscripcion = None
        if data.get('id_grupo'):
            inscripcion, error = procesar_inscripcion_webhook(alumno, data)
            if error:
                return Response(
                    {'error': error, 'alumno_id': alumno.id_alumno},
                    status=status.HTTP_400_BAD_REQUEST
                )

        return Response({
            'success': True,
            'message': 'Alumno creado exitosamente',
            'alumno_id': alumno.id_alumno,
            'inscripcion_id': inscripcion.id_inscripcion if inscripcion else None
        }, status=status.HTTP_201_CREATED)

    except Exception:
        logger.exception('Error al procesar la solicitud del webhook de Google Forms')
        return Response(
            {'error': 'Error al procesar la solicitud'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


# ENDPOINTS DE CONSULTA/DESCARGA DE REPORTES ASÍNCRONOS (Misión 10)

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated, EsAdministrador])
def estado_exportacion(request, reporte_id):
    """Estado de un reporte encolado: 'Procesando' | 'Completado' | 'Error'."""
    reporte = leer_estado_reporte(reporte_id)
    if reporte is None:
        return Response({'error': 'Reporte no encontrado'}, status=status.HTTP_404_NOT_FOUND)
    return Response(reporte)


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated, EsAdministrador])
def descargar_exportacion(request, reporte_id):
    """Descarga el archivo generado (solo si el reporte está 'Completado')."""
    reporte = leer_estado_reporte(reporte_id)
    if reporte is None:
        return Response({'error': 'Reporte no encontrado'}, status=status.HTTP_404_NOT_FOUND)
    if reporte.get('estatus') == 'Error':
        return Response(
            {'error': 'El reporte falló al generarse', 'detalle': reporte.get('detalle')},
            status=status.HTTP_409_CONFLICT
        )
    ruta = ruta_archivo_reporte(reporte_id, reporte)
    if ruta is None:
        return Response(
            {'error': 'El reporte aún se está procesando'},
            status=status.HTTP_409_CONFLICT
        )
    return FileResponse(
        open(ruta, 'rb'),
        as_attachment=True,
        filename=reporte.get('archivo', 'reporte.bin')
    )


# ENDPOINT DE INSCRIPCIÓN CON REPRESENTANTE ANIDADO

class AlumnoInscripcionAPIView(APIView):
    """
    Endpoint para inscribir un alumno junto con su representante legal
    en una sola operación atómica.
    Requiere autenticación JWT válida (IsAuthenticated).
    """
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = AlumnoInscripcionSerializer

    @swagger_auto_schema(
        tags=['Inscripciones'],
        operation_summary='Inscribir alumno con representante anidado',
        operation_description='Crea alumno, representante (idempotente por cédula), '
                              'vínculo AlumnoRepresentante e Inscripción en una transacción.',
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=['primer_nombre', 'primer_apellido', 'tipo_documento_identidad',
                      'numero_documento_identidad', 'fecha_nacimiento', 'genero',
                      'representante', 'id_grupo'],
            properties={
                'primer_nombre': openapi.Schema(type=openapi.TYPE_STRING),
                'primer_apellido': openapi.Schema(type=openapi.TYPE_STRING),
                'tipo_documento_identidad': openapi.Schema(type=openapi.TYPE_STRING),
                'numero_documento_identidad': openapi.Schema(type=openapi.TYPE_STRING),
                'cedula_escolar': openapi.Schema(type=openapi.TYPE_STRING),
                'fecha_nacimiento': openapi.Schema(type=openapi.TYPE_STRING, format='date'),
                'genero': openapi.Schema(type=openapi.TYPE_STRING),
                'representante': openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    required=['cedula', 'nombre', 'apellido', 'telefono'],
                    properties={
                        'cedula': openapi.Schema(type=openapi.TYPE_STRING),
                        'nombre': openapi.Schema(type=openapi.TYPE_STRING),
                        'apellido': openapi.Schema(type=openapi.TYPE_STRING),
                        'telefono': openapi.Schema(type=openapi.TYPE_STRING),
                        'correo': openapi.Schema(type=openapi.TYPE_STRING, format='email'),
                    },
                ),
                'id_grupo': openapi.Schema(type=openapi.TYPE_INTEGER),
                'fecha_inscripcion': openapi.Schema(type=openapi.TYPE_STRING, format='date-time'),
                'monto_pago': openapi.Schema(type=openapi.TYPE_NUMBER),
            },
        ),
        responses={
            201: openapi.Response('Inscripción creada exitosamente'),
            400: openapi.Response('Error de validación'),
            401: openapi.Response('No autenticado'),
        },
    )
    def post(self, request, *args, **kwargs):
        serializer = AlumnoInscripcionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        inscripcion = serializer.save()
        return Response(
            {
                'success': True,
                'message': 'Inscripción creada exitosamente',
                'inscripcion_id': inscripcion.id_inscripcion,
                'alumno_id': inscripcion.alumno.id_alumno,
            },
            status=status.HTTP_201_CREATED,
        )


# ENDPOINTS DE CONTROL DINÁMICO DE INSCRIPCIONES EXTERNAS

class InscripcionDocenteExternaAPIView(APIView):
    """
    Endpoint público para inscripción externa de alumnos.

    - GET  /api/academico/inscripcion-externa/?token=...  → formulario HTML
      móvil para que el representante se inscriba sin usuario en la plataforma.
    - POST /api/academico/inscripcion-externa/?token=...  → crea la inscripción.

    Accesible por URL externa sin sesión JWT (AllowAny).
    Valida un token de acceso seguro y el estado del periodo de inscripción
    antes de crear el alumno y su inscripción.
    """
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [PublicFormThrottle]
    serializer_class = AlumnoInscripcionSerializer

    def _validar_periodo(self, request):
        """
        Compartido por GET y POST: extrae el token de la URL, busca el periodo
        y valida que esté disponible. Devuelve (periodo, Response_de_error).
        """
        token = request.query_params.get('token')
        if not token:
            return None, Response(
                {
                    'success': False,
                    'error': 'Este enlace ha vencido o no es válido. Comuníquese con la dirección del plantel para solicitar un nuevo enlace.',
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            periodo = PeriodoInscripcion.objects.get(token_acceso=token)
        except PeriodoInscripcion.DoesNotExist:
            return None, Response(
                {
                    'success': False,
                    'error': 'Este enlace ha vencido o no es válido. Comuníquese con la dirección del plantel para solicitar un nuevo enlace.',
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        except Exception:
            logger.debug('Error buscando PeriodoInscripcion por token', exc_info=True)
            return None, Response(
                {
                    'success': False,
                    'error': 'Este enlace ha vencido o no es válido. Comuníquese con la dirección del plantel para solicitar un nuevo enlace.',
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        if not periodo.esta_disponible():
            return None, Response(
                {
                    'success': False,
                    'error': 'Este enlace ha vencido o no es válido. Comuníquese con la dirección del plantel para solicitar un nuevo enlace.',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return periodo, None

    def get(self, request, *args, **kwargs):
        """
        Renderiza el formulario público de inscripción (HTML móvil).

        Si el token es inválido o el periodo no está disponible, devuelve un
        JSON de error con el código correspondiente (403/400).
        """
        periodo, error = self._validar_periodo(request)
        if error is not None:
            accept = request.META.get('HTTP_ACCEPT', '')
            if 'text/html' in accept.lower():
                return render(
                    request,
                    'inscripcion_externa_cerrada.html',
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return error

        from apps.core.models import Institucion
        token = request.query_params.get('token') or ''
        institucion_id = periodo.institucion_id or 1
        cache_key = f'inscripcion_catalogo_inst_{institucion_id}_tok_{token}'
        cached = cache.get(cache_key)

        if cached is None:
            institucion = periodo.institucion or Institucion.objects.filter(pk=1).first()
            nombre_institucion = getattr(institucion, 'nombre', None) or 'Plataforma Escolar'

            # Grupos disponibles para el selector, con etiqueta legible (aislados por institución).
            grupos = (
                GruposAcademicos.objects
                .select_related('grado', 'seccion', 'turno', 'nivel')
                .filter(periodo__activo=True, periodo__institucion_id=institucion_id)
                .order_by('nivel__nombre_nivel', 'grado__orden', 'seccion__nombre_seccion')
            )
            grupos_data = [
                {
                    'id': g.id_grupo,
                    'etiqueta': (
                        f"{g.grado.nombre_grado} '{g.seccion.nombre_seccion}'"
                        f" — {g.turno.nombre_turno}"
                        + (f" ({g.nivel.nombre_nivel})" if g.nivel else '')
                    ),
                }
                for g in grupos
            ]

            profesores_data = [
                {
                    'id': p.id_profesor,
                    'nombre': f"{p.primer_nombre} {p.primer_apellido}".strip(),
                }
                for p in Profesores.objects.filter(institucion_id=institucion_id).order_by('primer_nombre', 'primer_apellido')
            ]

            cached = {
                'nombre_institucion': nombre_institucion,
                'grupos': grupos_data,
                'profesores': profesores_data,
            }
            cache.set(cache_key, cached, 60)

        return render(
            request,
            'inscripcion_externa.html',
            {
                'periodo': periodo,
                'nombre_institucion': cached['nombre_institucion'],
                'grupos': cached['grupos'],
                'profesores': cached['profesores'],
                'token': token,
            },
        )

    def post(self, request, *args, **kwargs):
        # 1) Extraer el token de la URL y validar el periodo (helper compartido).
        periodo, error = self._validar_periodo(request)
        if error is not None:
            return error

        # 2) Procesar la inscripción con el serializador existente.
        serializer = AlumnoInscripcionSerializer(
            data=request.data,
            context={'periodo_inscripcion_externa': periodo},
        )
        if serializer.is_valid():
            try:
                inscripcion = serializer.save()
                return Response(
                    {
                        'success': True,
                        'message': 'Inscripción creada exitosamente.',
                        'inscripcion_id': inscripcion.id_inscripcion,
                        'alumno_id': inscripcion.alumno.id_alumno,
                    },
                    status=status.HTTP_201_CREATED,
                )
            except Exception:
                logger.debug('Error creando inscripción externa', exc_info=True)
                return Response(
                    {'success': False, 'error': 'Error interno al procesar la inscripción.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        return Response(
            {'success': False, 'errors': serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )


class AlternarUrlInscripcionAPIView(APIView):
    """
    Endpoint para alternar el estado del switch de inscripción (activo_manual).

    Requiere rol administrador.
    """
    permission_classes = [EsAdministrador]

    def patch(self, request, pk, *args, **kwargs):
        try:
            qs = PeriodoInscripcion.objects.all()
            if not getattr(request.user, 'es_superadmin', False):
                inst_id = getattr(request.user, 'institucion_id', None) or 1
                qs = qs.filter(institucion_id=inst_id)
            periodo = qs.get(pk=pk)
        except PeriodoInscripcion.DoesNotExist:
            return Response(
                {'success': False, 'error': 'Periodo de inscripción no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception:
            logger.debug('Error buscando PeriodoInscripcion por pk', exc_info=True)
            return Response(
                {'success': False, 'error': 'Error interno al buscar el periodo.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        activo_manual = request.data.get('activo_manual')
        if activo_manual is None:
            return Response(
                {'success': False, 'error': 'El campo activo_manual es requerido.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        periodo.activo_manual = bool(activo_manual)
        periodo.save()

        return Response(
            {
                'success': True,
                'message': f'Estado de inscripción actualizado: {"activo" if periodo.activo_manual else "inactivo"}.',
                'activo_manual': periodo.activo_manual,
                'token_acceso': periodo.token_acceso,
            },
            status=status.HTTP_200_OK,
        )


# ENDPOINTS DE PERIODOS DE INSCRIPCION (ADMIN): LISTADO, CREACIÓN Y EDICIÓN

class PeriodoInscripcionListCreateAPIView(TenantQuerysetMixin, ListCreateAPIView):
    """
    Listado y creación de periodos de inscripción para el panel administrativo.

    - GET  /api/academico/periodos/          → lista todos los periodos.
    - POST /api/academico/periodos/          → crea un periodo nuevo (el
      token_acceso se autogenera en el modelo).

    Devuelve pk, nombre, fechas, estado del switch (activo_manual) y
    token_acceso. Requiere rol administrador.
    """
    permission_classes = [EsAdministrador]
    serializer_class = PeriodoInscripcionSerializer
    queryset = PeriodoInscripcion.objects.all()
    pagination_class = None
    tenant_lookup_field = 'institucion_id'

    @swagger_auto_schema(
        tags=['Periodos de Inscripción'],
        operation_summary='Listar periodos de inscripción',
        operation_description='Retorna todos los periodos de inscripción con su pk, '
                              'nombre, calendario, activo_manual y token_acceso. '
                              'Requiere rol administrador.',
        responses={
            200: PeriodoInscripcionSerializer(many=True),
            401: openapi.Response('No autenticado'),
            403: openapi.Response('Se requiere rol administrador'),
        },
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @swagger_auto_schema(
        tags=['Periodos de Inscripción'],
        operation_summary='Crear periodo de inscripción',
        operation_description='Crea un periodo nuevo con nombre y calendario. '
                              'El token_acceso de la URL pública se autogenera. '
                              'Requiere rol administrador.',
        request_body=PeriodoInscripcionSerializer,
        responses={
            201: PeriodoInscripcionSerializer,
            400: openapi.Response('Error de validación'),
            401: openapi.Response('No autenticado'),
            403: openapi.Response('Se requiere rol administrador'),
        },
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class PeriodoInscripcionPublicoAPIView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [PublicFormThrottle]

    def get(self, request, token=None, *args, **kwargs):
        tok = token or request.query_params.get('token')
        if not tok:
            return Response(
                {'detail': 'Token de acceso requerido.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            periodo = PeriodoInscripcion.objects.get(token_acceso=tok)
        except PeriodoInscripcion.DoesNotExist:
            return Response(
                {'detail': 'El enlace de inscripción no existe.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        if not periodo.activo_manual:
            return Response(
                {'detail': 'El formulario de inscripción se encuentra cerrado temporalmente.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response({
            'id': periodo.id,
            'nombre': periodo.nombre,
            'fecha_inicio': periodo.fecha_inicio,
            'fecha_fin': periodo.fecha_fin,
            'activo_manual': periodo.activo_manual,
            'activo': periodo.activo_manual,
        }, status=status.HTTP_200_OK)


class PeriodoInscripcionDetailAPIView(TenantQuerysetMixin, RetrieveUpdateDestroyAPIView):
    """
    Detalle, edición y eliminación de un periodo de inscripción para el panel administrativo.

    - GET    /api/academico/periodos/<id>/          → detalle del periodo.
    - PATCH  /api/academico/periodos/<id>/          → edición parcial (nombre,
      fecha_inicio, fecha_fin) desde el formulario del frontend.
    - DELETE /api/academico/periodos/<id>/          → elimina el periodo.

    Requiere rol administrador.
    """
    permission_classes = [EsAdministrador]
    serializer_class = PeriodoInscripcionSerializer
    queryset = PeriodoInscripcion.objects.all()
    tenant_lookup_field = 'institucion_id'

    @swagger_auto_schema(
        tags=['Periodos de Inscripción'],
        operation_summary='Detalle de un periodo de inscripción',
        operation_description='Retorna el periodo con su pk, nombre, calendario, '
                              'activo_manual y token_acceso. Requiere rol administrador.',
        responses={
            200: PeriodoInscripcionSerializer,
            401: openapi.Response('No autenticado'),
            403: openapi.Response('Se requiere rol administrador'),
            404: openapi.Response('Periodo no encontrado'),
        },
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @swagger_auto_schema(
        tags=['Periodos de Inscripción'],
        operation_summary='Editar periodo de inscripción',
        operation_description='Actualización parcial (PATCH) del nombre y las fechas '
                              'del periodo. Valida que fecha_fin > fecha_inicio. '
                              'Requiere rol administrador.',
        request_body=PeriodoInscripcionSerializer,
        responses={
            200: PeriodoInscripcionSerializer,
            400: openapi.Response('Error de validación'),
            401: openapi.Response('No autenticado'),
            403: openapi.Response('Se requiere rol administrador'),
            404: openapi.Response('Periodo no encontrado'),
        },
    )
    def patch(self, request, *args, **kwargs):
        return super().patch(request, *args, **kwargs)

    @swagger_auto_schema(
        tags=['Periodos de Inscripción'],
        operation_summary='Eliminar periodo de inscripción',
        operation_description='Elimina permanentemente un periodo de inscripción. '
                              'Si el periodo estaba activo, el enlace público deja '
                              'de funcionar. Requiere rol administrador.',
        responses={
            204: openapi.Response('Periodo eliminado'),
            401: openapi.Response('No autenticado'),
            403: openapi.Response('Se requiere rol administrador'),
            404: openapi.Response('Periodo no encontrado'),
        },
    )
    def delete(self, request, *args, **kwargs):
        return super().delete(request, *args, **kwargs)


class CargaCalificacionesDocenteExternaAPIView(APIView):
    """
    Endpoint retirado: la carga masiva de calificaciones numéricas no tiene
    una interfaz activa ni una persistencia de dominio implementada.

    - POST /api/academico/calificaciones/cargar-externa/?token=...
    """
    permission_classes = [permissions.AllowAny]
    throttle_classes = [PublicFormThrottle]

    @swagger_auto_schema(
        tags=['Calificaciones'],
        operation_summary='Carga masiva de calificaciones deshabilitada',
        operation_description='Esta ruta está deshabilitada porque no existe '
                              'una persistencia funcional conectada a la interfaz.',
        responses={
            501: openapi.Response('Carga masiva no implementada'),
        },
    )
    def post(self, request, *args, **kwargs):
        return Response(
            {
                'detail': (
                    'La carga masiva de calificaciones está deshabilitada; '
                    'esta función aún no cuenta con persistencia implementada.'
                ),
            },
            status=status.HTTP_501_NOT_IMPLEMENTED,
        )


class CargaCriteriosDocenteExternaAPIView(APIView):
    """
    Endpoint público para la carga masiva de criterios cualitativos por los
    docentes (sección completa de alumnos).

    - POST /api/academico/calificaciones/cargar-criterios-externa/?token=...

    Accesible por URL externa sin sesión JWT (AllowAny). Valida el token del
    lapso y que el periodo esté abierto (esta_abierto(): switch manual +
    fecha límite) antes de persistir con guardar_lote_criterios(), que
    garantiza atomicidad (rollback total) e idempotencia (update_or_create).
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes = [PublicBatchThrottle]
    serializer_class = CargaMasivaCriteriosSerializer

    @swagger_auto_schema(
        tags=['Calificaciones'],
        operation_summary='Obtener datos del grupo, criterios y alumnos para carga externa (docente externo)',
        operation_description='Retorna el grupo académico vinculado al token, la lista de criterios de evaluación dinámicos de esa sección y los alumnos inscritos activos. Requiere token válido y periodo abierto. Acceso sin sesión JWT.',
        manual_parameters=[
            openapi.Parameter(
                'token', openapi.IN_QUERY, type=openapi.TYPE_STRING,
                description='Token seguro del periodo de calificación.',
            ),
        ],
        responses={
            200: openapi.Response('Datos del grupo, criterios y alumnos'),
            400: openapi.Response('Periodo cerrado'),
            403: openapi.Response('Token ausente o inválido'),
            404: openapi.Response('No hay grupos con criterios para este lapso'),
        },
    )
    def get(self, request, *args, **kwargs):
        # 1) Gobernanza del acceso docente (servicio único): token ->
        #    periodo vigente. Las excepciones de dominio se traducen aquí
        #    a la respuesta HTTP correspondiente.
        token = request.query_params.get('token')
        try:
            periodo = PeriodoAccesoService.resolver_y_validar_periodo(token)
        except TokenInvalidoError as exc:
            return Response({'detail': exc.message}, status=status.HTTP_403_FORBIDDEN)
        except PeriodoCerradoError as exc:
            return Response({'detail': exc.message}, status=status.HTTP_400_BAD_REQUEST)

        # 2) Datos del lapso para la interfaz de carga (grupo, criterios y
        #    alumnos): lectura encapsulada en el servicio, con consultas
        #    consolidadas en 3 SQL (sin N+1). Las excepciones de dominio
        #    se traducen aquí a la respuesta HTTP correspondiente.
        try:
            datos = CalificacionesService.obtener_datos_carga_criterios(periodo)
        except GrupoSinCriteriosError as exc:
            return Response(
                {'success': False, 'error': exc.message},
                status=status.HTTP_404_NOT_FOUND,
            )
        except CalificacionesServiceError:
            return Response(
                {'success': False, 'error': 'Acceso denegado.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        return Response(datos, status=status.HTTP_200_OK)

    @swagger_auto_schema(
        tags=['Calificaciones'],
        operation_summary='Carga masiva de criterios cualitativos por sección (docente externo)',
        operation_description='Recibe el lote de evaluaciones de criterios '
                              'cualitativos de una sección para un lapso '
                              'abierto y lo persiste de forma atómica e '
                              'idempotente. Acceso por token en la URL sin '
                              'sesión JWT.',
        manual_parameters=[
            openapi.Parameter(
                'token', openapi.IN_QUERY, type=openapi.TYPE_STRING,
                description='Token seguro del periodo de calificación.',
            ),
        ],
        request_body=CargaMasivaCriteriosSerializer,
        responses={
            200: openapi.Response('Lote guardado (desglose creadas/actualizadas)'),
            400: openapi.Response('Periodo cerrado, datos inválidos o reglas de negocio'),
            403: openapi.Response('Token ausente o inválido'),
        },
    )
    def post(self, request, *args, **kwargs):
        # 1) Gobernanza del acceso docente (servicio único): token ->
        #    periodo vigente. Las excepciones de dominio se traducen aquí
        #    a la respuesta HTTP correspondiente.
        token = request.query_params.get('token')
        try:
            periodo = PeriodoAccesoService.resolver_y_validar_periodo(token)
        except TokenInvalidoError as exc:
            return Response({'detail': exc.message}, status=status.HTTP_403_FORBIDDEN)
        except PeriodoCerradoError as exc:
            return Response({'detail': exc.message}, status=status.HTTP_400_BAD_REQUEST)

        # 2) Validación sintáctica del lote de criterios.
        serializer = self.serializer_class(data=request.data)
        if not serializer.is_valid():
            return Response(
                {'success': False, 'error': 'Datos inválidos.', 'details': serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 3) Persistencia atómica e idempotente del lote de criterios.
        try:
            resumen = serializer.guardar_lote_criterios(periodo_objeto=periodo)
        except ValidationError as exc:
            # El rollback total y la auditoría (logger.debug) ya ocurrieron
            # dentro de guardar_lote_criterios(); aquí se traduce a respuesta 400.
            detalle = exc.message_dict if hasattr(exc, 'message_dict') else exc.messages
            return Response(
                {'success': False,
                 'error': 'Una o más evaluaciones incumplen las reglas de calificación; no se guardó ninguna.',
                 'details': detalle},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except IntegrityError:
            logger.debug('Error de integridad guardando lote de criterios', exc_info=True)
            return Response(
                {'success': False, 'error': 'El lote referencia alumnos, criterios o grupos inexistentes.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.debug('Error inesperado guardando lote de criterios', exc_info=True)
            return Response(
                {'success': False, 'error': 'No se pudieron guardar las evaluaciones de criterios.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response({'success': True, **resumen}, status=status.HTTP_200_OK)


class ConfiguracionPeriodoCalificacionViewSet(viewsets.ModelViewSet):
    """
    Control administrativo de los periodos (lapsos) de calificación.

    Requiere rol administrador. Permite al personal administrativo del panel escolar:
    - Consultar los lapsos existentes (Diciembre, Abril, Julio).
    - Modificar la fecha límite de carga de notas.
    - Alternar el switch manual 'activo_manual' de apertura/cierre.

    Rutas (registradas en el DefaultRouter de academico):
    - GET/POST  /api/academico/periodos-calificacion/
    - GET/PUT/PATCH/DELETE /api/academico/periodos-calificacion/{pk}/
    """
    queryset = PeriodoCalificacion.objects.all().order_by('numero_periodo')
    serializer_class = PeriodoCalificacionSerializer
    permission_classes = [EsAdministrador]
    pagination_class = None

    def perform_destroy(self, instance):
        """
        CalificacionLiteral referencia al periodo con PROTECT: eliminarlo con
        notas registradas se traduce en un 400 auditado (no en un 500 crudo).
        """
        try:
            instance.delete()
        except ProtectedError:
            logger.debug(
                'Intento de eliminar PeriodoCalificacion %s con calificaciones asociadas',
                instance.pk, exc_info=True,
            )
            raise exceptions.ValidationError(
                'No se puede eliminar el periodo porque tiene calificaciones registradas.'
            )



class DescargaInformeDescriptivoAPIView(APIView):
    """
    Endpoint administrativo para descargar el Informe Descriptivo Trimestral
    de un alumno en un lapso de calificación determinado.

    - GET /api/academico/calificaciones/informe-lapso-pdf/<int:alumno_id>/<int:periodo_id>/

    Requiere autenticación JWT (IsAuthenticated): uso exclusivo del personal
    administrativo de la plataforma escolar.
    """

    permission_classes = [permissions.IsAuthenticated, EsAdministrador]

    def get(self, request, *args, **kwargs):
        id_alumno = kwargs.get('alumno_id') or request.query_params.get('id_alumno')
        id_periodo = kwargs.get('periodo_id') or request.query_params.get('id_periodo')

        if not id_alumno or not id_periodo:
            return Response(
                {'success': False, 'error': 'Se requieren id_alumno e id_periodo.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            pdf_buffer, filename = ReportesService.generar_informe_descriptivo(
                id_alumno, id_periodo,
            )
        except (AlumnoNoEncontradoError, PeriodoNoEncontradoError) as exc:
            return Response(
                {'success': False, 'error': exc.message},
                status=status.HTTP_404_NOT_FOUND,
            )
        except ReporteError as exc:
            return Response(
                {'success': False, 'error': exc.message},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        response = FileResponse(
            pdf_buffer,
            content_type='application/pdf',
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response


def _obtener_contexto_boleta_cualitativa(alumno_id, periodo_id):
    alumno = Alumnos.objects.get(pk=alumno_id)
    periodo = PeriodoCalificacion.objects.get(pk=periodo_id)
    evaluaciones = list(
        EvaluacionLapsoCriterio.objects.filter(
            alumno=alumno,
            periodo=periodo,
        ).select_related('criterio')
    )
    aprendizajes_alcanzados = []
    try:
        for aprendizaje in (
            AprendizajeAlcanzado.objects.filter(
                alumno=alumno,
                periodo=periodo,
            ).select_related('criterio').order_by('orden', 'id')
        ):
            try:
                criterio_nombre = (
                    aprendizaje.criterio.descripcion_criterio
                    if aprendizaje.criterio_id and aprendizaje.criterio else ''
                )
            except Exception:
                criterio_nombre = ''
            aprendizajes_alcanzados.append({
                'texto': aprendizaje.texto,
                'sugerencias': aprendizaje.sugerencias,
                'indicador': aprendizaje.indicador,
                'orden': aprendizaje.orden,
                'criterio_id': aprendizaje.criterio_id,
                'criterio_nombre': criterio_nombre,
            })
    except Exception:
        logger.debug('No se pudieron cargar aprendizajes alcanzados', exc_info=True)

    inscripcion = None
    try:
        inscripcion = Inscripciones.objects.filter(
            alumno=alumno,
            estado_inscripcion='Activa',
        ).select_related(
            'grupo__grado',
            'grupo__seccion',
            'grupo__periodo',
            'grupo__profesor_director',
        ).first()
    except Exception:
        logger.debug('No se pudo cargar inscripción activa', exc_info=True)

    datos_grupo = {}
    if inscripcion and getattr(inscripcion, 'grupo_id', None):
        try:
            grupo = inscripcion.grupo
        except Exception:
            grupo = None
        if grupo:
            docente = None
            try:
                docente = grupo.profesor_director
            except Exception:
                docente = None
            if docente is None:
                try:
                    docente = alumno.id_profesor_encargado
                except Exception:
                    docente = None

            nombre_representante = ''
            try:
                representante = alumno.representantes_vinculados.filter(
                    es_principal=True,
                ).select_related('representante').first()
                if representante and representante.representante:
                    persona = representante.representante
                    nombre_representante = ' '.join(filter(None, [
                        persona.primer_nombre,
                        persona.segundo_nombre,
                        persona.primer_apellido,
                        persona.segundo_apellido,
                    ])).strip()
            except Exception:
                nombre_representante = ''

            nombre_docente = ' '.join(filter(None, [
                getattr(docente, 'primer_nombre', None),
                getattr(docente, 'segundo_nombre', None),
                getattr(docente, 'primer_apellido', None),
                getattr(docente, 'segundo_apellido', None),
            ])).strip()
            grado_nombre = ''
            seccion_nombre = ''
            periodo_nombre = ''
            try:
                grado_nombre = grupo.grado.nombre_grado if grupo.grado else ''
            except Exception:
                grado_nombre = ''
            try:
                seccion_nombre = grupo.seccion.nombre_seccion if grupo.seccion else ''
            except Exception:
                seccion_nombre = ''
            try:
                periodo_nombre = grupo.periodo.nombre_periodo if grupo.periodo else ''
            except Exception:
                periodo_nombre = ''

            datos_grupo = {
                'grado': grado_nombre,
                'seccion': seccion_nombre,
                'docente': nombre_docente,
                'proyecto_aprendizaje': getattr(grupo, 'observaciones', '') or '',
                'periodo_escolar': periodo_nombre,
                'representante': nombre_representante,
            }

    return alumno, periodo, evaluaciones, datos_grupo, aprendizajes_alcanzados


class DescargaBoletaCualitativaAPIView(APIView):
    """
    Endpoint para descargar la Boleta Cualitativa (Informe Descriptivo)
    con el formato especificado en el Excel.

    - GET /api/academico/calificaciones/boleta-cualitativa-pdf/<int:alumno_id>/<int:periodo_id>/

    Requiere autenticación JWT (IsAuthenticated).
    """

    permission_classes = [permissions.IsAuthenticated, EsAdministrador]

    def get(self, request, *args, **kwargs):
        id_alumno = kwargs.get('alumno_id') or request.query_params.get('id_alumno')
        id_periodo = kwargs.get('periodo_id') or request.query_params.get('id_periodo')

        if not id_alumno or not id_periodo:
            return Response(
                {'success': False, 'error': 'Se requieren id_alumno e id_periodo.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            (
                alumno,
                periodo,
                evaluaciones,
                datos_grupo,
                aprendizajes_alcanzados,
            ) = _obtener_contexto_boleta_cualitativa(id_alumno, id_periodo)

            pdf_buffer = generar_pdf_boleta_cualitativa(
                alumno=alumno,
                periodo=periodo,
                evaluaciones=evaluaciones,
                datos_grupo=datos_grupo,
                aprendizajes_alcanzados=aprendizajes_alcanzados,
            )

            cedula = alumno.cedula_escolar or alumno.numero_documento_identidad or ''
            nombre_archivo = f"Boleta_Cualitativa_{alumno.primer_nombre}_{alumno.primer_apellido}_{cedula.replace('/', '_')}.pdf"

        except Alumnos.DoesNotExist:
            return Response(
                {'success': False, 'error': 'Alumno no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except PeriodoCalificacion.DoesNotExist:
            return Response(
                {'success': False, 'error': 'Periodo no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as exc:
            logger.error('Error generando boleta cualitativa: %s', exc, exc_info=True)
            return Response(
                {'success': False, 'error': 'Error generando la boleta cualitativa.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        response = FileResponse(
            pdf_buffer,
            content_type='application/pdf',
        )
        response['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'
        return response


class DescargaBoletaCualitativaExcelAPIView(APIView):
    """Descarga la boleta cualitativa individual en formato Word editable (.docx)."""

    permission_classes = [permissions.IsAuthenticated, EsAdministrador]

    def get(self, request, *args, **kwargs):
        id_alumno = kwargs.get('alumno_id') or request.query_params.get('id_alumno')
        id_periodo = kwargs.get('periodo_id') or request.query_params.get('id_periodo')
        if not id_alumno or not id_periodo:
            return Response(
                {'success': False, 'error': 'Se requieren id_alumno e id_periodo.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            (
                alumno,
                periodo,
                evaluaciones,
                datos_grupo,
                aprendizajes_alcanzados,
            ) = _obtener_contexto_boleta_cualitativa(id_alumno, id_periodo)
            docx_buffer = generar_docx_boleta_cualitativa(
                alumno=alumno,
                periodo=periodo,
                evaluaciones=evaluaciones,
                datos_grupo=datos_grupo,
                aprendizajes_alcanzados=aprendizajes_alcanzados,
            )
            cedula = str(
                alumno.cedula_escolar
                or alumno.numero_documento_identidad
                or alumno.pk
            ).replace('/', '_').replace(' ', '_')
            nombre_archivo = f"Boleta_{cedula}_Lapso{periodo.numero_periodo}.docx"
        except Alumnos.DoesNotExist:
            return Response(
                {'success': False, 'error': 'Alumno no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except PeriodoCalificacion.DoesNotExist:
            return Response(
                {'success': False, 'error': 'Periodo no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as exc:
            logger.error('Error generando boleta cualitativa Word (.docx): %s', exc, exc_info=True)
            return Response(
                {'success': False, 'error': 'Error generando la boleta cualitativa en Word.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        response = FileResponse(
            docx_buffer,
            content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        )
        response['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'
        return response


# SERVICIO B: CONSTANCIA DE PROSECUCIÓN FINAL (VEREDICTO ANUAL DE JULIO)

class RegistrarConstanciaProsecucionAPIView(APIView):
    """
    Registro administrativo de la Constancia de Prosecución Final.

    Guarda en MariaDB el veredicto definitivo anual del alumno emitido en
    Julio (literal final A-E y grado de promoción). Uso exclusivo del
    personal administrativo y de la Dirección de la escuela desde la
    plataforma escolar: requiere autenticación JWT (IsAuthenticated).
    """

    permission_classes = [permissions.IsAuthenticated, EsAdministrador]

    def post(self, request, *args, **kwargs):
        serializer = ConstanciaProsecucionFinalSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(
                {
                    'success': True,
                    'message': 'Constancia de prosecución final registrada correctamente.',
                    'constancia': serializer.data,
                },
                status=status.HTTP_201_CREATED,
            )
        return Response(
            {'success': False, 'error': serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )


class DescargaConstanciaProsecucionAPIView(APIView):
    """
    Endpoint administrativo para descargar la Constancia de Prosecución Final
    (boleta oficial única de Julio) en Excel (.xlsx).

    - GET /api/academico/calificaciones/prosecucion-final-xlsx/<int:alumno_id>/

    Recupera al alumno y su constancia correspondiente al año escolar actual
    (periodo académico activo en ``periodos_academicos``) y genera un libro
    de Excel listo para imprimir, con espacio reservado en la parte superior
    para pegar el logo del Ministerio y el escudo regional. Requiere
    autenticación JWT (IsAuthenticated).
    """

    permission_classes = [permissions.IsAuthenticated, EsAdministrador]

    def get(self, request, alumno_id, *args, **kwargs):
        try:
            xlsx_buffer, filename = ReportesService.generar_constancia_prosecucion_xlsx(
                alumno_id,
            )
        except (AlumnoNoEncontradoError, ConstanciaNoEncontradaError) as exc:
            return Response(
                {'success': False, 'error': exc.message},
                status=status.HTTP_404_NOT_FOUND,
            )
        except ReporteError as exc:
            return Response(
                {'success': False, 'error': exc.message},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        response = FileResponse(
            xlsx_buffer,
            content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response


class AsistenciaPublicaGruposAPIView(APIView):
    """
    Endpoint público para listar grupos disponibles para tomar asistencia.
    Autenticado por URLTokenAsistenciaAuthentication (token público).
    """
    authentication_classes = [URLTokenAsistenciaAuthentication]
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [PublicFormThrottle]

    def get(self, request):
        config = getattr(request.user, 'token_periodo', None)
        if not isinstance(config, ConfiguracionAsistenciaPublica):
            return Response(
                {'detail': 'Token de asistencia requerido.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        inst_id = config.institucion_id or 1
        cache_key = f'asistencia_grupos_inst_{inst_id}_tok_{config.token_acceso}_dia_{config.fecha_dia}'
        cached_data = cache.get(cache_key)
        if cached_data is not None:
            return Response(cached_data)

        grupos = _grupos_autorizados_por_enlace(config).select_related(
            'grado', 'seccion', 'turno'
        )

        data = [
            {
                'id_grupo': g.id_grupo,
                'grado': g.grado.nombre_grado,
                'seccion': g.seccion.nombre_seccion,
                'turno': g.turno.nombre_turno,
            }
            for g in grupos
        ]
        serializer = GrupoPublicoSerializer(data=data, many=True)
        serializer.is_valid(raise_exception=True)
        cache.set(cache_key, serializer.data, 60)
        return Response(serializer.data)


class AsistenciaPublicaAlumnosAPIView(APIView):
    """
    Endpoint público para obtener alumnos de un grupo específico.
    Autenticado por URLTokenAsistenciaAuthentication (token público).
    Recibe grupo_id como query parameter.
    """
    authentication_classes = [URLTokenAsistenciaAuthentication]
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [PublicFormThrottle]

    def get(self, request):
        config = getattr(request.user, 'token_periodo', None)
        if not isinstance(config, ConfiguracionAsistenciaPublica):
            return Response(
                {'detail': 'Token de asistencia requerido.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        grupo_id = request.query_params.get('grupo_id')
        if not grupo_id:
            return Response(
                {'detail': 'grupo_id es requerido'},
                status=status.HTTP_400_BAD_REQUEST
            )
        try:
            grupo_id = int(grupo_id)
        except (TypeError, ValueError):
            return Response(
                {'detail': 'grupo_id debe ser un identificador numérico.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            grupo = _grupos_autorizados_por_enlace(config).get(id_grupo=grupo_id)
        except GruposAcademicos.DoesNotExist:
            return Response(
                {'detail': 'Grupo no encontrado'},
                status=status.HTTP_404_NOT_FOUND
            )

        # Obtener alumnos inscritos activos en este grupo
        inscripciones = Inscripciones.objects.filter(
            grupo=grupo,
            estado_inscripcion='Activa',
        ).select_related('alumno')

        data = []
        for inscripcion in inscripciones:
            alumno = inscripcion.alumno
            data.append({
                'id_alumno': alumno.id_alumno,
                'nombre_completo': f"{alumno.primer_nombre} {alumno.primer_apellido}",
                'cedula_escolar': alumno.cedula_escolar or '',
                'numero_documento': alumno.numero_documento_identidad or '',
            })

        serializer = AlumnoPublicoSerializer(data=data, many=True)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.data)


class RegistrarAsistenciaPublicaAPIView(APIView):
    """
    Endpoint público para registrar asistencia masiva de alumnos.
    Autenticado por URLTokenAsistenciaAuthentication (token público).
    Recibe grupo_id y lista de asistencias en el body.
    """
    authentication_classes = [URLTokenAsistenciaAuthentication]
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [PublicBatchThrottle]

    def post(self, request):
        config = getattr(request.user, 'token_periodo', None)
        if not isinstance(config, ConfiguracionAsistenciaPublica):
            return Response(
                {'detail': 'Token de asistencia requerido.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        grupo_id = request.data.get('grupo_id')
        asistencias = request.data.get('asistencias', [])

        if not grupo_id:
            return Response(
                {'detail': 'grupo_id es requerido'},
                status=status.HTTP_400_BAD_REQUEST
            )
        try:
            grupo_id = int(grupo_id)
        except (TypeError, ValueError):
            return Response(
                {'detail': 'grupo_id debe ser un identificador numérico.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not asistencias or not isinstance(asistencias, list):
            return Response(
                {'detail': 'asistencias debe ser una lista no vacía'},
                status=status.HTTP_400_BAD_REQUEST
            )
        if len(asistencias) > 100:
            return Response(
                {'detail': 'Se permite un máximo de 100 alumnos por solicitud.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            grupo = _grupos_autorizados_por_enlace(config).get(id_grupo=grupo_id)
        except GruposAcademicos.DoesNotExist:
            return Response(
                {'detail': 'Grupo no encontrado'},
                status=status.HTTP_404_NOT_FOUND
            )

        errores = []
        datos_validados = []
        alumnos_vistos = set()

        for indice, item in enumerate(asistencias):
            if not isinstance(item, dict):
                errores.append({
                    'indice': indice,
                    'errores': 'Cada asistencia debe ser un objeto.',
                })
                continue

            serializer = RegistroAsistenciaInputSerializer(data=item)
            if not serializer.is_valid():
                errores.append({
                    'id_alumno': item.get('id_alumno'),
                    'errores': serializer.errors,
                })
                continue

            datos = serializer.validated_data
            alumno_id = datos['id_alumno']
            if datos['fecha'] != config.fecha_dia:
                errores.append({
                    'id_alumno': alumno_id,
                    'errores': {'fecha': ['La fecha no corresponde al enlace de asistencia.']},
                })
                continue
            if alumno_id in alumnos_vistos:
                errores.append({
                    'id_alumno': alumno_id,
                    'errores': {'id_alumno': ['El alumno está repetido en la solicitud.']},
                })
                continue
            alumnos_vistos.add(alumno_id)
            datos_validados.append(datos)

        if errores:
            return Response(
                {'detail': 'No se registró ninguna asistencia.', 'errores': errores},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            # 1 sola consulta para validar pertenencia de todos los alumnos al grupo
            alumnos_inscritos = set(
                Inscripciones.objects.filter(
                    grupo=grupo,
                    estado_inscripcion='Activa',
                ).values_list('alumno_id', flat=True)
            )
            for datos in datos_validados:
                if datos['id_alumno'] not in alumnos_inscritos:
                    errores.append({
                        'id_alumno': datos['id_alumno'],
                        'errores': {'id_alumno': ['El alumno no pertenece al grupo autorizado.']},
                    })

            if errores:
                return Response(
                    {'detail': 'No se registró ninguna asistencia.', 'errores': errores},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # 1 sola consulta para obtener registros de asistencia existentes del día
            existentes = {
                a.alumno_id: a
                for a in Asistencias.objects.filter(
                    grupo=grupo,
                    fecha=config.fecha_dia,
                    alumno_id__in=alumnos_vistos,
                )
            }

            por_crear = []
            por_actualizar = []
            for datos in datos_validados:
                alumno_id = datos['id_alumno']
                existente = existentes.get(alumno_id)
                if existente is None:
                    por_crear.append(
                        Asistencias(
                            alumno_id=alumno_id,
                            grupo=grupo,
                            fecha=datos['fecha'],
                            estado=datos['estado'],
                        )
                    )
                else:
                    existente.estado = datos['estado']
                    por_actualizar.append(existente)

            if por_crear:
                Asistencias.objects.bulk_create(por_crear)
            if por_actualizar:
                Asistencias.objects.bulk_update(por_actualizar, ['estado'])

        return Response({
            'creados': len(por_crear),
            'actualizados': len(por_actualizar),
        }, status=status.HTTP_200_OK)


def _grupos_autorizados_por_enlace(config):
    return GruposAcademicos.objects.filter(
        periodo__activo=True,
        periodo__institucion_id=config.institucion_id or 1,
        periodo__fecha_inicio__lte=config.fecha_dia,
        periodo__fecha_fin__gte=config.fecha_dia,
    )


class ConfiguracionAsistenciaPublicaViewSet(TenantQuerysetMixin, viewsets.ModelViewSet):
    """
    ViewSet para gestionar la configuración de asistencia pública desde el panel
    administrativo (sección Config. Enlaces).

    Permite al administrador:
      - Ver la configuración actual (activo/inactivo, token_acceso).
      - Activar o desactivar el enlace público de asistencia.
      - Regenerar el token_acceso si es necesario.

    Solo accesible para administradores (EsAdministrador).
    """
    queryset = ConfiguracionAsistenciaPublica.objects.all()
    serializer_class = ConfiguracionAsistenciaPublicaSerializer
    permission_classes = [EsAdministrador]
    tenant_lookup_field = 'institucion_id'

    def perform_update(self, serializer):
        # Si se desactiva, se mantiene el token pero se marca inactivo.
        # Si se activa y no tiene token, se genera uno automáticamente en save().
        serializer.save()

    @action(detail=False, methods=['post'], url_path='alternar-estado')
    def alternar_estado(self, request):
        """
        Alterna el estado activo/inactivo de la configuración de asistencia pública.
        Si no existe ninguna configuración para hoy, la crea con activo=True.
        """
        today = timezone.localdate()
        inst_id = getattr(request.user, 'institucion_id', None) or 1
        qs = ConfiguracionAsistenciaPublica.objects.filter(institucion_id=inst_id)
        config = qs.filter(fecha_dia=today).first() or qs.first()
        if not config:
            config = ConfiguracionAsistenciaPublica.objects.create(
                fecha_dia=today,
                activo=True,
                institucion_id=inst_id,
            )
        else:
            config.activo = not config.activo
            config.save()

        serializer = self.get_serializer(config)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=False, methods=['post'], url_path='regenerar-token')
    def regenerar_token(self, request):
        """
        Regenera el token_acceso de la configuración de asistencia pública.
        Si no existe, la crea con un nuevo token.
        """
        today = timezone.localdate()
        inst_id = getattr(request.user, 'institucion_id', None) or 1
        qs = ConfiguracionAsistenciaPublica.objects.filter(institucion_id=inst_id)
        config = qs.filter(fecha_dia=today).first() or qs.first()
        if not config:
            config = ConfiguracionAsistenciaPublica.objects.create(
                fecha_dia=today,
                activo=False,
                institucion_id=inst_id,
            )
        config.token_acceso = secrets.token_urlsafe(32)
        config.save()

        serializer = self.get_serializer(config)
        return Response(serializer.data, status=status.HTTP_200_OK)


class ConfiguracionInstitucionalAPIView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request, *args, **kwargs):
        config = ConfiguracionInstitucional.get_solo()
        serializer = ConfiguracionInstitucionalSerializer(config)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, *args, **kwargs):
        serializer = ConfiguracionInstitucionalSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(
                {'success': True, 'configuracion': serializer.data},
                status=status.HTTP_201_CREATED,
            )
        return Response(
            {'success': False, 'error': serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    def put(self, request, *args, **kwargs):
        config = ConfiguracionInstitucional.get_solo()
        serializer = ConfiguracionInstitucionalSerializer(config, data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(
                {'success': True, 'configuracion': serializer.data},
                status=status.HTTP_200_OK,
            )
        return Response(
            {'success': False, 'error': serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    def patch(self, request, *args, **kwargs):
        config = ConfiguracionInstitucional.get_solo()
        serializer = ConfiguracionInstitucionalSerializer(config, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(
                {'success': True, 'configuracion': serializer.data},
                status=status.HTTP_200_OK,
            )
        return Response(
            {'success': False, 'error': serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )


class ConstanciaProsecucionAlumnoAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated, EsAdministrador]

    def get(self, request, alumno_id, *args, **kwargs):
        try:
            alumno = Alumnos.objects.get(pk=alumno_id)
        except Alumnos.DoesNotExist:
            return Response(
                {'success': False, 'error': 'Alumno no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        periodo = request.query_params.get('periodo_escolar', '')
        queryset = ConstanciaProsecucionFinal.objects.filter(alumno=alumno)
        if periodo:
            queryset = queryset.filter(periodo_escolar=periodo)
        constancia = queryset.first()

        if constancia is None:
            return Response(
                {'success': False, 'error': 'No hay constancia de prosecución registrada para este alumno.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = ConstanciaProsecucionFinalSerializer(constancia)
        return Response(
            {'success': True, 'constancia': serializer.data},
            status=status.HTTP_200_OK,
        )

    def post(self, request, alumno_id, *args, **kwargs):
        try:
            alumno = Alumnos.objects.get(pk=alumno_id)
        except Alumnos.DoesNotExist:
            return Response(
                {'success': False, 'error': 'Alumno no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        periodo = request.data.get('periodo_escolar', '')
        if not periodo:
            return Response(
                {'success': False, 'error': 'periodo_escolar es requerido.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Normalizar fecha_expedicion: aceptar DD/MM/YYYY o YYYY-MM-DD;
        # si viene vacía, usar la fecha local por defecto.
        fecha_expedicion_raw = request.data.get('fecha_expedicion', '')
        fecha_expedicion = None
        if fecha_expedicion_raw:
            for fmt in ('%d/%m/%Y', '%Y-%m-%d'):
                try:
                    from datetime import datetime
                    fecha_expedicion = datetime.strptime(fecha_expedicion_raw, fmt).date()
                    break
                except (ValueError, TypeError):
                    continue
        if fecha_expedicion is None:
            from django.utils import timezone
            fecha_expedicion = timezone.localdate()

        try:
            constancia, created = ConstanciaProsecucionFinal.objects.update_or_create(
                alumno=alumno,
                periodo_escolar=periodo,
                defaults={
                    'literal_final': request.data.get('literal_final', '') or '',
                    'promovido_al_grado': request.data.get('promovido_al_grado', '') or '',
                    'grado_cursado': request.data.get('grado_cursado', '') or '',
                    'lugar_expedicion': request.data.get('lugar_expedicion', '') or '',
                    'fecha_expedicion': fecha_expedicion,
                },
            )
        except Exception as exc:
            return Response(
                {'success': False, 'detail': str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = ConstanciaProsecucionFinalSerializer(constancia)
        return Response(
            {
                'success': True,
                'constancia': serializer.data,
                'created': created,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class ExportarConstanciasLoteAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated, EsAdministrador]

    def get(self, request, *args, **kwargs):
        grado_id = request.query_params.get('grado')
        seccion_id = request.query_params.get('seccion')
        periodo = request.query_params.get('periodo', '')

        if not grado_id or not seccion_id:
            return Response(
                {'success': False, 'error': 'grado y seccion son requeridos.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            grupos = GruposAcademicos.objects.select_related(
                'grado', 'seccion'
            ).filter(
                grado_id=grado_id,
                seccion_id=seccion_id,
            )

            if periodo:
                constancias = ConstanciaProsecucionFinal.objects.filter(
                    alumno__inscripciones__grupo__in=grupos,
                    periodo_escolar=periodo,
                ).distinct()
            else:
                constancias = ConstanciaProsecucionFinal.objects.filter(
                    alumno__inscripciones__grupo__in=grupos,
                ).distinct()

            if not constancias.exists():
                return Response(
                    {'success': False, 'error': 'No hay constancias de prosecución para el grado y sección seleccionados.'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            xlsx_buffer, filename = ReportesService.generar_constancias_lote_xlsx(
                constancias,
            )

            response = FileResponse(
                xlsx_buffer,
                content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            )
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response

        except ReporteError as exc:
            return Response(
                {'success': False, 'error': exc.message},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class ExportarBoletasDescriptivasLoteAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated, EsAdministrador]

    def get(self, request, *args, **kwargs):
        grado_id = request.query_params.get('grado')
        seccion_id = request.query_params.get('seccion')
        lapso_raw = request.query_params.get('lapso')
        periodo_id = request.query_params.get('periodo')

        if not grado_id or not seccion_id or not lapso_raw:
            return Response(
                {'success': False, 'error': 'grado, seccion y lapso son requeridos.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            grado_id = int(grado_id)
            seccion_id = int(seccion_id)
            lapso = int(lapso_raw)
        except (TypeError, ValueError):
            return Response(
                {'success': False, 'error': 'grado, seccion y lapso deben ser valores válidos.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if lapso not in (1, 2, 3):
            return Response(
                {'success': False, 'error': 'El lapso debe ser 1, 2 o 3.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            if periodo_id:
                try:
                    periodo_escolar = PeriodosAcademicos.objects.get(pk=int(periodo_id))
                except (TypeError, ValueError):
                    return Response(
                        {'success': False, 'error': 'El período escolar seleccionado no es válido.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                except PeriodosAcademicos.DoesNotExist:
                    return Response(
                        {'success': False, 'error': 'Período escolar no encontrado.'},
                        status=status.HTTP_404_NOT_FOUND,
                    )
            else:
                periodo_escolar = PeriodosAcademicos.objects.filter(
                    activo=True,
                ).order_by('-fecha_inicio').first()
                if periodo_escolar is None:
                    return Response(
                        {'success': False, 'error': 'No hay un período escolar activo.'},
                        status=status.HTTP_404_NOT_FOUND,
                    )

            grupo = GruposAcademicos.objects.select_related(
                'grado__id_nivel',
                'nivel',
                'seccion',
                'periodo',
                'profesor_director',
            ).filter(
                grado_id=grado_id,
                seccion_id=seccion_id,
                periodo_id=periodo_escolar.pk,
            ).first()
            if grupo is None:
                return Response(
                    {'success': False, 'error': 'No existe un grupo para el grado, sección y período seleccionados.'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            nombres_nivel = (
                getattr(getattr(grupo, 'nivel', None), 'nombre_nivel', ''),
                getattr(
                    getattr(grupo.grado, 'id_nivel', None),
                    'nombre_nivel',
                    '',
                ),
                getattr(grupo.grado, 'nombre_grado', ''),
            )
            if any(
                'inicial' in nombre.casefold() or 'preescolar' in nombre.casefold()
                for nombre in nombres_nivel
            ):
                return Response(
                    {
                        'success': False,
                        'error': 'Las boletas descriptivas cualitativas solo están disponibles para Educación Primaria; Inicial/Preescolar no es evaluable en este formato.',
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                periodo_calificacion = PeriodoCalificacion.objects.get(
                    numero_periodo=lapso,
                )
            except PeriodoCalificacion.DoesNotExist:
                return Response(
                    {'success': False, 'error': f'No está configurado el lapso {lapso}.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            inscripciones = list(
                Inscripciones.objects.filter(
                    grupo=grupo,
                    estado_inscripcion='Activa',
                ).select_related(
                    'alumno__id_profesor_encargado',
                    'alumno__representantes_vinculados__representante',
                ).order_by(
                    'alumno__primer_apellido',
                    'alumno__primer_nombre',
                    'alumno_id',
                )
            )
            alumnos_unicos = {}
            for inscripcion in inscripciones:
                alumnos_unicos.setdefault(inscripcion.alumno_id, inscripcion)
            inscripciones = list(alumnos_unicos.values())
            if not inscripciones:
                return Response(
                    {
                        'success': False,
                        'error': 'No se encontraron estudiantes inscritos en el grado y sección seleccionados',
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            alumno_ids = list(alumnos_unicos)
            criterios = list(
                CriterioPeriodo.objects.filter(
                    periodo=periodo_calificacion,
                    criterio__grupo=grupo,
                ).select_related('criterio').order_by(
                    'criterio__materia_nombre',
                    'criterio_id',
                )
            )
            evaluaciones_por_alumno = defaultdict(list)
            for evaluacion in EvaluacionLapsoCriterio.objects.filter(
                alumno_id__in=alumno_ids,
                periodo=periodo_calificacion,
                criterio__grupo=grupo,
            ).select_related('criterio').order_by('alumno_id', 'criterio_id'):
                evaluaciones_por_alumno[evaluacion.alumno_id].append(evaluacion)

            aprendizajes_por_alumno = defaultdict(list)
            aprendizajes = AprendizajeAlcanzado.objects.filter(
                alumno_id__in=alumno_ids,
                periodo=periodo_calificacion,
            ).filter(
                Q(criterio__grupo=grupo) | Q(criterio__isnull=True)
            ).select_related('criterio').order_by('alumno_id', 'orden', 'id')
            for aprendizaje in aprendizajes:
                aprendizajes_por_alumno[aprendizaje.alumno_id].append({
                    'texto': aprendizaje.texto,
                    'sugerencias': aprendizaje.sugerencias,
                    'indicador': aprendizaje.indicador,
                    'orden': aprendizaje.orden,
                    'criterio_id': aprendizaje.criterio_id,
                    'criterio_nombre': (
                        aprendizaje.criterio.descripcion_criterio
                        if aprendizaje.criterio_id and aprendizaje.criterio
                        else ''
                    ),
                })

            items = []
            for inscripcion in inscripciones:
                alumno = inscripcion.alumno
                evaluaciones_por_criterio = {
                    evaluacion.criterio_id: evaluacion
                    for evaluacion in evaluaciones_por_alumno[alumno.pk]
                }
                evaluaciones = []
                for registro in criterios:
                    criterio = registro.criterio
                    evaluaciones.append(
                        evaluaciones_por_criterio.pop(
                            criterio.pk,
                            SimpleNamespace(
                                criterio=criterio,
                                criterio_id=criterio.pk,
                                indicador='',
                                sugerencias='',
                            ),
                        )
                    )
                evaluaciones.extend(evaluaciones_por_criterio.values())

                docente = grupo.profesor_director or alumno.id_profesor_encargado
                representante_nombre = ''
                try:
                    vinculo = alumno.representantes_vinculados
                except Alumnos.representantes_vinculados.RelatedObjectDoesNotExist:
                    vinculo = None
                if vinculo and vinculo.es_principal and vinculo.representante:
                    representante = vinculo.representante
                    representante_nombre = ' '.join(filter(None, (
                        representante.primer_nombre,
                        representante.segundo_nombre,
                        representante.primer_apellido,
                        representante.segundo_apellido,
                    ))).strip()

                datos_grupo = {
                    'grado': grupo.grado.nombre_grado,
                    'seccion': grupo.seccion.nombre_seccion,
                    'docente': ' '.join(filter(None, (
                        getattr(docente, 'primer_nombre', None),
                        getattr(docente, 'segundo_nombre', None),
                        getattr(docente, 'primer_apellido', None),
                        getattr(docente, 'segundo_apellido', None),
                    ))).strip(),
                    'proyecto_aprendizaje': getattr(grupo, 'observaciones', '') or '',
                    'periodo_escolar': periodo_escolar.nombre_periodo,
                    'representante': representante_nombre,
                }
                items.append((
                    alumno,
                    periodo_calificacion,
                    evaluaciones,
                    datos_grupo,
                    aprendizajes_por_alumno[alumno.pk],
                ))

            grado_archivo = get_valid_filename(grupo.grado.nombre_grado)
            seccion_archivo = get_valid_filename(grupo.seccion.nombre_seccion)
            filename = (
                f'Boletas_Descriptivas_{grado_archivo}_{seccion_archivo}_'
                f'Lapso{lapso}.docx'
            )
            docx_buffer, filename = generar_docx_boletas_lote(
                items,
                filename=filename,
            )
        except Exception as exc:
            logger.error(
                'Error generando lote de boletas descriptivas: %s',
                exc,
                exc_info=True,
            )
            return Response(
                {'success': False, 'error': 'No se pudo generar el lote de boletas descriptivas en Word.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        response = FileResponse(
            docx_buffer,
            content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response


@swagger_auto_schema(tags=['Materias'])
class MateriaViewSet(TenantQuerysetMixin, viewsets.ModelViewSet):
    """CRUD Multi-Tenant de asignaturas de Media General."""

    queryset = Materia.objects.all()
    serializer_class = MateriaSerializer
    permission_classes = [EsProfesorOAdmin]
    pagination_class = None
    tenant_lookup_field = 'institucion_id'


@swagger_auto_schema(tags=['Calificaciones Numéricas'])
class CalificacionNumericaViewSet(TenantQuerysetMixin, viewsets.ModelViewSet):
    """Gestión Multi-Tenant de calificaciones numéricas (1–20) y boleta consolidada."""

    queryset = CalificacionNumerica.objects.select_related('materia', 'alumno', 'grupo').all()
    serializer_class = CalificacionNumericaSerializer
    permission_classes = [EsProfesorOAdmin]
    filterset_fields = ['alumno', 'grupo', 'materia', 'lapso']
    tenant_lookup_field = 'institucion_id'

    @action(detail=False, methods=['post'], url_path='guardar-lote')
    def guardar_lote(self, request):
        serializer = CalificacionNumericaLoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data

        inst_id = getattr(request.user, 'institucion_id', None) or 1
        grupo = GruposAcademicos.objects.filter(
            pk=datos['grupo_id'],
            periodo__institucion_id=inst_id,
        ).first()
        if grupo is None:
            return Response(
                {'detail': 'Grupo no encontrado en la institución.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        materia = Materia.objects.filter(
            pk=datos['materia_id'],
            institucion_id=inst_id,
            activa=True,
        ).first()
        if materia is None:
            return Response(
                {'detail': 'Materia no encontrada o inactiva en la institución.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        notas_items = datos['notas']
        alumnos_ids = {item['alumno_id'] for item in notas_items}
        alumnos_validos = set(
            Inscripciones.objects.filter(
                grupo=grupo,
                alumno_id__in=alumnos_ids,
                estado_inscripcion='Activa',
            ).values_list('alumno_id', flat=True)
        )
        faltantes = alumnos_ids - alumnos_validos
        if faltantes:
            return Response(
                {
                    'detail': 'Algunos alumnos no tienen inscripción activa en este grupo.',
                    'alumnos_invalidos': sorted(faltantes),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        creados = 0
        actualizados = 0
        with transaction.atomic():
            existentes = {
                c.alumno_id: c
                for c in CalificacionNumerica.objects.filter(
                    institucion_id=inst_id,
                    grupo=grupo,
                    materia=materia,
                    lapso=datos['lapso'],
                    alumno_id__in=alumnos_ids,
                )
            }
            por_crear = []
            por_actualizar = []
            for item in notas_items:
                aid = item['alumno_id']
                obs = (item.get('observaciones') or '').strip() or None
                existente = existentes.get(aid)
                if existente is None:
                    por_crear.append(
                        CalificacionNumerica(
                            institucion_id=inst_id,
                            alumno_id=aid,
                            grupo=grupo,
                            materia=materia,
                            lapso=datos['lapso'],
                            nota=item['nota'],
                            observaciones=obs,
                        )
                    )
                else:
                    existente.nota = item['nota']
                    existente.observaciones = obs
                    por_actualizar.append(existente)

            if por_crear:
                CalificacionNumerica.objects.bulk_create(por_crear)
                creados = len(por_crear)
            if por_actualizar:
                CalificacionNumerica.objects.bulk_update(por_actualizar, ['nota', 'observaciones'])
                actualizados = len(por_actualizar)

        return Response(
            {'creados': creados, 'actualizados': actualizados},
            status=status.HTTP_200_OK,
        )

    @action(detail=False, methods=['get'], url_path='boleta-consolidada')
    def boleta_consolidada(self, request):
        from apps.academico.services.boleta_numerica import construir_boleta_consolidada

        alumno_id = request.query_params.get('alumno_id')
        grupo_id = request.query_params.get('grupo_id')
        if not alumno_id or not grupo_id:
            return Response(
                {'detail': 'Debe indicar alumno_id y grupo_id.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            alumno_id = int(alumno_id)
            grupo_id = int(grupo_id)
        except (TypeError, ValueError):
            return Response(
                {'detail': 'alumno_id y grupo_id deben ser enteros.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        inst_id = getattr(request.user, 'institucion_id', None) or 1
        boleta = construir_boleta_consolidada(
            alumno_id=alumno_id,
            grupo_id=grupo_id,
            institucion_id=inst_id,
        )
        if boleta is None:
            return Response(
                {'detail': 'No se encontró el alumno o grupo en esta institución.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(boleta, status=status.HTTP_200_OK)

    @action(detail=False, methods=['get'], url_path='descargar-boleta')
    def descargar_boleta(self, request):
        from apps.academico.reports_boleta_numerica import generar_docx_boleta_numerica

        alumno_id = request.query_params.get('alumno_id')
        grupo_id = request.query_params.get('grupo_id')
        if not alumno_id or not grupo_id:
            return Response(
                {'detail': 'Debe indicar alumno_id y grupo_id.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            alumno_id = int(alumno_id)
            grupo_id = int(grupo_id)
        except (TypeError, ValueError):
            return Response(
                {'detail': 'alumno_id y grupo_id deben ser enteros.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        inst_id = getattr(request.user, 'institucion_id', None) or 1
        resultado = generar_docx_boleta_numerica(
            alumno_id=alumno_id,
            grupo_id=grupo_id,
            institucion_id=inst_id,
        )
        if resultado is None:
            return Response(
                {'detail': 'No se encontró el alumno o grupo en esta institución.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        docx_buffer, filename = resultado
        response = FileResponse(
            docx_buffer,
            content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response
