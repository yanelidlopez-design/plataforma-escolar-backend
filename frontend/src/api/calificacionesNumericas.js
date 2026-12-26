import axiosInstance from './axiosInstance';

/**
 * calificacionesNumericas.js - Servicios API para Media General (escala 1–20).
 */

export const getMaterias = (gradoId = null) =>
  axiosInstance.get('/academico/materias/', {
    params: gradoId ? { grado: gradoId } : undefined,
  });

export const getCalificacionesNumericas = (params) =>
  axiosInstance.get('/academico/calificaciones-numericas/', { params });

export const guardarLoteNumerico = (payload) =>
  axiosInstance.post('/academico/calificaciones-numericas/guardar-lote/', payload);

export const getBoletaConsolidada = (alumnoId, grupoId) =>
  axiosInstance.get('/academico/calificaciones-numericas/boleta-consolidada/', {
    params: { alumno_id: alumnoId, grupo_id: grupoId },
  });

export const descargarBoletaWord = (alumnoId, grupoId) =>
  axiosInstance.get('/academico/calificaciones-numericas/descargar-boleta/', {
    params: { alumno_id: alumnoId, grupo_id: grupoId },
    responseType: 'blob',
  });
