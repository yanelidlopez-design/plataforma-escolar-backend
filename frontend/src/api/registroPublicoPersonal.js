import axiosInstance from './axiosInstance';

/**
 * registroPublicoPersonal.js - Servicios para el Registro Público de Personal.
 * Endpoints bajo /api/core/registro-publico-personal/
 *
 * Admin (JWT requerido):
 *   - listarEnlaces(): Listar todos los enlaces de registro de personal
 *   - crearEnlace(data): Crear un nuevo enlace
 *   - actualizarEnlace(id, data): Actualizar un enlace existente (activo/inactivo)
 *   - eliminarEnlace(id): Eliminar un enlace
 *   - obtenerEnlace(id): Obtener un enlace por ID
 *
 * Público (sin autenticación):
 *   - validarToken(token): Validar un token público de registro de personal
 *   - registrarPersonal(token, data): Registrar personal mediante token válido
 */

// Admin: listar enlaces
export const listarEnlacesRegistroPersonal = () =>
  axiosInstance.get('/core/registro-publico-personal/');

// Admin: crear enlace
export const crearEnlaceRegistroPersonal = (data) =>
  axiosInstance.post('/core/registro-publico-personal/', data);

// Admin: actualizar enlace (PATCH)
export const actualizarEnlaceRegistroPersonal = (id, data) =>
  axiosInstance.patch(`/core/registro-publico-personal/${id}/`, data);

// Admin: eliminar enlace
export const eliminarEnlaceRegistroPersonal = (id) =>
  axiosInstance.delete(`/core/registro-publico-personal/${id}/`);

// Admin: obtener enlace por ID
export const obtenerEnlaceRegistroPersonal = (id) =>
  axiosInstance.get(`/core/registro-publico-personal/${id}/`);

// Público: validar token
export const validarTokenRegistroPersonal = (token) =>
  axiosInstance.get(`/core/registro-publico-personal/publico/${token}/`);

// Público: registrar personal
export const registrarPersonalPublico = (token, data) =>
  axiosInstance.post('/core/registro-publico-personal/registrar/', data, {
    params: { token },
  });