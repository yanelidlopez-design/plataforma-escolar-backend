from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    DireccionesViewSet,
    ConfiguracionPlantelViewSet,
    PeriodosAcademicosViewSet,
    NivelesEducativosViewSet,
    TurnosViewSet,
    GradosAcademicosViewSet,
    SeccionesViewSet,
    UsuariosViewSet,
    ConfiguracionAsistenciaPublicaViewSet,
    RegistroPublicoPersonalViewSet,
    CalificacionPublicaEnlaceViewSet,
    asistencia_publica_link,
    asistencia_publica_redirect,
    asistencia_publica_token,
    CustomTokenObtainPairView,
    custom_token_logout,
    solicitar_restauracion_contrasena,
    confirmar_restauracion_contrasena,
    BuzonSoporteListCreateAPIView,
    BuzonSoporteDetailAPIView,
    registro_publico_personal_token,
    registro_publico_personal_registrar,
    calificacion_publica_token,
    calificacion_publica_estudiantes,
    calificacion_publica_guardar,
    calificacion_publica_crear_criterio,
    demo_login,
    InstitucionesSaaSListCreateAPIView,
    InstitucionSaaSDetailAPIView,
    MiInstitucionAPIView,
)

router = DefaultRouter()
router.register(r'direcciones', DireccionesViewSet)
router.register(r'plantel', ConfiguracionPlantelViewSet)
router.register(r'periodos', PeriodosAcademicosViewSet)
router.register(r'niveles', NivelesEducativosViewSet)
router.register(r'turnos', TurnosViewSet)
router.register(r'grados', GradosAcademicosViewSet)
router.register(r'secciones', SeccionesViewSet)
router.register(r'usuarios', UsuariosViewSet)
router.register(r'asistencia-publica', ConfiguracionAsistenciaPublicaViewSet)
router.register(r'registro-publico-personal', RegistroPublicoPersonalViewSet, basename='registro-publico-personal')
router.register(r'calificacion-publica', CalificacionPublicaEnlaceViewSet, basename='calificacion-publica')

urlpatterns = [
    path('token/', CustomTokenObtainPairView.as_view()),
    path('demo-login/', demo_login, name='demo_login'),
    path('logout/', custom_token_logout),
    path('password-reset/request/', solicitar_restauracion_contrasena, name='solicitar-restauracion-contrasena'),
    path('password-reset/confirm/', confirmar_restauracion_contrasena, name='confirmar-restauracion-contrasena'),
    path('asistencia/link/', asistencia_publica_link, name='asistencia-publica-link'),
    path('asistencia/<str:token>/', asistencia_publica_redirect, name='asistencia-publica-redirect'),
    path('asistencia-publica/publico/<str:token>/', asistencia_publica_token, name='asistencia-publica-token'),
    path('asistencia-publica/publico/', asistencia_publica_token, name='asistencia-publica-token-query'),
    path('buzon/', BuzonSoporteListCreateAPIView.as_view(), name='buzon-list-create'),
    path('buzon/<int:pk>/', BuzonSoporteDetailAPIView.as_view(), name='buzon-detail'),
    path('registro-publico-personal/publico/<str:token>/', registro_publico_personal_token, name='registro-publico-personal-token'),
    path('registro-publico-personal/publico/', registro_publico_personal_token, name='registro-publico-personal-token-query'),
    path('registro-publico-personal/registrar/', registro_publico_personal_registrar, name='registro-publico-personal-registrar'),
    path('calificacion-publica/publico/estudiantes/', calificacion_publica_estudiantes, name='calificacion-publica-estudiantes'),
    path('calificacion-publica/publico/<str:token>/', calificacion_publica_token, name='calificacion-publica-token'),
    path('calificacion-publica/publico/', calificacion_publica_token, name='calificacion-publica-token-query'),
    path('calificacion-publica/criterios/crear/', calificacion_publica_crear_criterio, name='calificacion-publica-crear-criterio'),
    path('calificacion-publica/guardar/', calificacion_publica_guardar, name='calificacion-publica-guardar'),
    path('saas/instituciones/', InstitucionesSaaSListCreateAPIView.as_view(), name='saas-instituciones-list-create'),
    path('saas/instituciones/<int:pk>/', InstitucionSaaSDetailAPIView.as_view(), name='saas-instituciones-detail'),
    path('mi-institucion/', MiInstitucionAPIView.as_view(), name='mi-institucion'),
    path('', include(router.urls)),
]
