import axiosInstance from './axiosInstance';

/**
 * saas.js - Servicios API exclusivos para el panel SuperAdmin SaaS.
 * Endpoints bajo /api/core/saas/
 */

export const listarInstituciones = () =>
  axiosInstance.get('/core/saas/instituciones/');

export const crearInstitucionConAdmin = (payload) =>
  axiosInstance.post('/core/saas/instituciones/', payload);

export const actualizarInstitucion = (id, payload) =>
  axiosInstance.patch(`/core/saas/instituciones/${id}/`, payload);

export const eliminarInstitucion = (id) =>
  axiosInstance.delete(`/core/saas/instituciones/${id}/`);
