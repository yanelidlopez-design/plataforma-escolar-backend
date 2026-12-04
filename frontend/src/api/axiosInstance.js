import axios from 'axios';
import { toast } from 'react-toastify';
import { reportarErrorSistema } from './buzon';

/**
 * axiosInstance - Instancia configurada de axios para consumir la API Django.
 * Incluye el token JWT en cada petición si existe en localStorage.
 */
const axiosInstance = axios.create({
  baseURL: '/api',
  headers: {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  },
});

let refreshRequest = null;

const PUBLIC_ROUTE_PREFIXES = [
  '/login',
  '/recuperar-contrasena',
  '/inscripcion-externa',
  '/asistencia-publica',
  '/asistencia',
  '/registro-personal',
  '/calificaciones-publica',
  '/externo',
];

const isPublicRoute = () =>
  PUBLIC_ROUTE_PREFIXES.some((p) => window.location.pathname.startsWith(p));

// Interceptor para inyectar el token JWT en cada petición
axiosInstance.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('access_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Interceptor para manejar errores de autenticación (401) y errores 500
axiosInstance.interceptors.response.use(
  (response) => response,
  async (error) => {
    const request = error.config;

    if (
      error.response?.status === 403
      && error.response?.data?.detail === 'Modo Exhibición: esta función es solo de lectura para demostración.'
    ) {
      toast.info(error.response.data.detail);
    }

    // --- Manejo de errores 500: reporte silencioso al buzón de soporte ---
    if (
      error.response?.status === 500 &&
      request &&
      !request.url.includes('/core/buzon/')
    ) {
      try {
        await reportarErrorSistema({
          tipo: 'ERROR_SISTEMA',
          asunto: `Error 500 en ${request.method?.toUpperCase() || 'GET'} ${request.url}`,
          descripcion: error.message || 'Error interno del servidor (500)',
          url_origen: window.location.href,
          traza_error: `User-Agent: ${navigator.userAgent}\nEndpoint: ${request.url}\nStatus: 500\nFecha: ${new Date().toISOString()}`,
        });
      } catch (e) {
        // Si falla el reporte silencioso, no interrumpir la respuesta principal
      }
    }

    // --- Manejo de errores de autenticación (401) ---
    if (error.response?.status === 401 && request && !request._retry) {
      const refreshToken = localStorage.getItem('refresh_token');
      if (refreshToken) {
        request._retry = true;
        try {
          if (!refreshRequest) {
            refreshRequest = axios.post('/api/token/refresh/', { refresh: refreshToken })
              .then((response) => {
                localStorage.setItem('access_token', response.data.access);
                return response.data.access;
              })
              .finally(() => {
                refreshRequest = null;
              });
          }
          const accessToken = await refreshRequest;
          request.headers = request.headers || {};
          request.headers.Authorization = `Bearer ${accessToken}`;
          return axiosInstance(request);
        } catch (refreshError) {
          localStorage.removeItem('access_token');
          localStorage.removeItem('refresh_token');
          if (!isPublicRoute()) {
            window.location.href = '/login';
          }
          return Promise.reject(refreshError);
        }
      }

      localStorage.removeItem('access_token');
      localStorage.removeItem('refresh_token');
      if (!isPublicRoute()) {
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);

export default axiosInstance;