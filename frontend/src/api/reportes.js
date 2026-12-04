import axiosInstance from './axiosInstance';

export const exportarBoletasDescriptivasLoteDOCX = ({
  grado,
  seccion,
  lapso,
  periodo,
}) => axiosInstance.get('/academico/boletas-descriptivas/lote/', {
  params: { grado, seccion, lapso, periodo },
  responseType: 'blob',
});
