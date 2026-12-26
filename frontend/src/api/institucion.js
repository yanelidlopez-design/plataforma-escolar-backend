import axiosInstance from './axiosInstance';

export const getMiInstitucion = () =>
  axiosInstance.get('/core/mi-institucion/');

export const actualizarMiInstitucion = (payload) =>
  axiosInstance.patch('/core/mi-institucion/', payload);
