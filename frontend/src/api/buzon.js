import axiosInstance from './axiosInstance';

/**
 * buzon.js - Servicios para el Buzón de Soporte
 * Endpoints bajo /api/core/buzon/
 */

export const enviarReporteBuzon = (data) =>
  axiosInstance.post('/core/buzon/', data);

export const listarReportesBuzon = (params) =>
  axiosInstance.get('/core/buzon/', { params });

export const obtenerReporteBuzon = (id) =>
  axiosInstance.get(`/core/buzon/${id}/`);

export const actualizarReporteBuzon = (id, data) =>
  axiosInstance.patch(`/core/buzon/${id}/`, data);

export const eliminarReporteBuzon = (id) =>
  axiosInstance.delete(`/core/buzon/${id}/`);

/**
 * Envía un reporte silencioso de error 500 desde el frontend.
 * Se usa desde el interceptor de Axios para evitar bucles infinitos.
 */
export const reportarErrorSistema = (data) =>
  axiosInstance.post('/core/buzon/', data);