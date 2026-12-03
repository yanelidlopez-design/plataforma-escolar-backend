import axiosInstance from './axiosInstance';

/**
 * calificacionPublica.js - Servicios para la Carga Pública de Calificaciones.
 * Endpoints bajo /api/core/calificacion-publica/
 *
 * Admin (JWT requerido):
 *   - listarEnlaces(): Listar todos los enlaces de calificación pública
 *   - crearEnlace(data): Crear un nuevo enlace
 *   - actualizarEnlace(id, data): Actualizar un enlace existente (activo/lapso_permitido)
 *   - eliminarEnlace(id): Eliminar un enlace
 *   - obtenerEnlace(id): Obtener un enlace por ID
 *
 * Público (sin autenticación):
 *   - validarToken(token): Validar un token público de calificación
 *   - obtenerEstudiantes(token, grado, seccion, lapso): Obtener nómina de estudiantes
 *   - guardarCalificaciones(data): Guardar lote de calificaciones mediante token
 */

// Admin: listar enlaces
export const listarEnlacesCalificacionPublica = () =>
  axiosInstance.get('/core/calificacion-publica/');

// Admin: crear enlace
export const crearEnlaceCalificacionPublica = (data) =>
  axiosInstance.post('/core/calificacion-publica/', data);

// Admin: actualizar enlace (PATCH)
export const actualizarEnlaceCalificacionPublica = (id, data) =>
  axiosInstance.patch(`/core/calificacion-publica/${id}/`, data);

// Admin: eliminar enlace
export const eliminarEnlaceCalificacionPublica = (id) =>
  axiosInstance.delete(`/core/calificacion-publica/${id}/`);

// Admin: obtener enlace por ID
export const obtenerEnlaceCalificacionPublica = (id) =>
  axiosInstance.get(`/core/calificacion-publica/${id}/`);

// Público: validar token
export const validarTokenCalificacionPublica = (token) =>
  axiosInstance.get(`/core/calificacion-publica/publico/${token}/`);

// Público: obtener estudiantes
export const obtenerEstudiantesCalificacionPublica = (token, grado, seccion, lapso) =>
  axiosInstance.get('/core/calificacion-publica/publico/estudiantes/', {
    params: { token, grado, seccion, lapso },
  });

// Público: guardar calificaciones
export const guardarCalificacionesPublica = (data) =>
  axiosInstance.post('/core/calificacion-publica/guardar/', data);

// Público: crear criterio cualitativo para un grupo y lapso
export const crearCriterioPublico = (data) =>
  axiosInstance.post('/core/calificacion-publica/criterios/crear/', data);