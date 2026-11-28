import { useEffect, useState } from 'react';
import {
  List,
  AlertCircle,
  Clock,
  CheckCircle2,
  Trash2,
  Edit3,
  Search,
  Filter,
  RotateCcw,
} from 'lucide-react';
import {
  listarReportesBuzon,
  actualizarReporteBuzon,
  eliminarReporteBuzon,
} from '../api/buzon';

const TIPO_LABELS = {
  SUGERENCIA: 'Sugerencia de Mejora',
  AVERIA: 'Reporte de Avería / Falla',
  ERROR_SISTEMA: 'Error de Sistema',
};

const TIPO_COLORS = {
  SUGERENCIA: 'bg-blue-100 text-blue-700',
  AVERIA: 'bg-orange-100 text-orange-700',
  ERROR_SISTEMA: 'bg-red-100 text-red-700',
};

const ESTADO_LABELS = {
  PENDIENTE: 'Pendiente',
  EN_REVISION: 'En Revisión',
  RESUELTO: 'Resuelto',
};

const ESTADO_COLORS = {
  PENDIENTE: 'bg-yellow-100 text-yellow-700',
  EN_REVISION: 'bg-blue-100 text-blue-700',
  RESUELTO: 'bg-green-100 text-green-700',
};

export default function BuzonAdmin() {
  const [reportes, setReportes] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [filtroTipo, setFiltroTipo] = useState('');
  const [filtroEstado, setFiltroEstado] = useState('');
  const [abierto, setAbierto] = useState(null);
  const [eliminando, setEliminando] = useState(null);
  const [error, setError] = useState('');
  const [exito, setExito] = useState('');

  const estadisticas = {
    pendientes: 0,
    averias: 0,
    errores: 0,
    resueltos: 0,
  };

  const cargarReportes = async () => {
    setCargando(true);
    setError('');
    try {
      const params = {};
      if (filtroTipo) params.tipo = filtroTipo;
      if (filtroEstado) params.estado = filtroEstado;
      const resp = await listarReportesBuzon(params);
      const data = resp.data;
      setReportes(data.results || data || []);

      // Calcular estadísticas
      const todos = data.results || data || [];
      estadisticas.pendientes = todos.filter((r) => r.estado === 'PENDIENTE').length;
      estadisticas.averias = todos.filter((r) => r.tipo === 'AVERIA').length;
      estadisticas.errores = todos.filter((r) => r.tipo === 'ERROR_SISTEMA').length;
      estadisticas.resueltos = todos.filter((r) => r.estado === 'RESUELTO').length;
    } catch (err) {
      setError('No se pudieron cargar los reportes.');
      console.error(err);
    } finally {
      setCargando(false);
    }
  };

  useEffect(() => {
    cargarReportes();
  }, [filtroTipo, filtroEstado]);

  const handleActualizarEstado = async (id, nuevoEstado) => {
    setAbierto(null);
    try {
      await actualizarReporteBuzon(id, { estado: nuevoEstado });
      setExito(`Reporte marcado como ${ESTADO_LABELS[nuevoEstado]}.`);
      setTimeout(() => setExito(''), 3000);
      cargarReportes();
    } catch (err) {
      setError('No se pudo actualizar el estado del reporte.');
    }
  };

  const handleEliminar = async (id) => {
    if (!window.confirm('¿Está seguro de eliminar este reporte?')) return;
    setEliminando(id);
    try {
      await eliminarReporteBuzon(id);
      setExito('Reporte eliminado.');
      setTimeout(() => setExito(''), 3000);
      cargarReportes();
    } catch (err) {
      setError('No se pudo eliminar el reporte.');
    } finally {
      setEliminando(null);
    }
  };

  const mostrarTraza = (traza) => {
    if (!traza) return 'Sin información técnica disponible.';
    return traza;
  };

  if (cargando) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary-600"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
            <List className="w-6 h-6 text-primary-600" />
            Buzón de Soporte
          </h1>
          <p className="text-sm text-gray-500">
            Gestión de sugerencias, reportes de averías y errores de sistema.
          </p>
        </div>
      </div>

      {/* Estadísticas */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="bg-white p-5 rounded-xl border border-gray-200">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm text-gray-500">Pendientes</p>
              <p className="text-2xl font-bold text-gray-900">{estadisticas.pendientes}</p>
            </div>
            <Clock className="w-8 h-8 text-yellow-500" />
          </div>
        </div>
        <div className="bg-white p-5 rounded-xl border border-gray-200">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm text-gray-500">Averías</p>
              <p className="text-2xl font-bold text-gray-900">{estadisticas.averias}</p>
            </div>
            <AlertCircle className="w-8 h-8 text-orange-500" />
          </div>
        </div>
        <div className="bg-white p-5 rounded-xl border border-gray-200">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm text-gray-500">Errores Sistema</p>
              <p className="text-2xl font-bold text-gray-900">{estadisticas.errores}</p>
            </div>
            <AlertCircle className="w-8 h-8 text-red-500" />
          </div>
        </div>
        <div className="bg-white p-5 rounded-xl border border-gray-200">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm text-gray-500">Resueltos</p>
              <p className="text-2xl font-bold text-gray-900">{estadisticas.resueltos}</p>
            </div>
            <CheckCircle2 className="w-8 h-8 text-green-500" />
          </div>
        </div>
      </div>

      {/* Filtros */}
      <div className="bg-white p-4 rounded-xl border border-gray-200">
        <div className="flex flex-col md:flex-row gap-4 items-end">
          <div className="relative w-full md:w-48">
            <Search className="absolute left-3 top-3 w-4 h-4 text-gray-400" />
            <select
              value={filtroTipo}
              onChange={(e) => setFiltroTipo(e.target.value)}
              className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded text-sm focus:ring-2 focus:ring-primary-500 focus:border-primary-500 outline-none bg-white"
            >
              <option value="">Todos los tipos</option>
              <option value="SUGERENCIA">Sugerencia de Mejora</option>
              <option value="AVERIA">Reporte de Avería</option>
              <option value="ERROR_SISTEMA">Error de Sistema</option>
            </select>
          </div>
          <div className="relative w-full md:w-48">
            <Filter className="absolute left-3 top-3 w-4 h-4 text-gray-400" />
            <select
              value={filtroEstado}
              onChange={(e) => setFiltroEstado(e.target.value)}
              className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded text-sm focus:ring-2 focus:ring-primary-500 focus:border-primary-500 outline-none bg-white"
            >
              <option value="">Todos los estados</option>
              <option value="PENDIENTE">Pendiente</option>
              <option value="EN_REVISION">En Revisión</option>
              <option value="RESUELTO">Resuelto</option>
            </select>
          </div>
          <button
            onClick={cargarReportes}
            className="ml-auto md:ml-0 flex items-center gap-2 bg-primary-600 text-white px-4 py-2 rounded hover:bg-primary-700 transition-colors text-sm"
          >
            <RotateCcw className="w-4 h-4" /> Actualizar
          </button>
        </div>
      </div>

      {/* Mensajes */}
      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error}
        </div>
      )}
      {exito && (
        <div className="rounded-lg border border-green-200 bg-green-50 p-4 text-sm text-green-700">
          {exito}
        </div>
      )}

      {/* Tabla de reportes */}
      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        <table className="w-full text-left">
          <thead className="bg-gray-50 border-b border-gray-200">
            <tr>
              <th className="px-4 py-3 text-xs font-semibold text-gray-600 uppercase">Fecha</th>
              <th className="px-4 py-3 text-xs font-semibold text-gray-600 uppercase">Tipo</th>
              <th className="px-4 py-3 text-xs font-semibold text-gray-600 uppercase">Estado</th>
              <th className="px-4 py-3 text-xs font-semibold text-gray-600 uppercase">Asunto</th>
              <th className="px-4 py-3 text-xs font-semibold text-gray-600 uppercase">Usuario</th>
              <th className="px-4 py-3 text-xs font-semibold text-gray-600 uppercase text-right">Acciones</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {reportes.length === 0 ? (
              <tr>
                <td colSpan="6" className="px-4 py-8 text-center text-gray-500">
                  No se encontraron reportes.
                </td>
              </tr>
            ) : (
              reportes.map((reporte) => (
                <tr key={reporte.id_buzon} className="hover:bg-gray-50">
                  <td className="px-4 py-3 text-sm text-gray-600">
                    {new Date(reporte.fecha_creacion).toLocaleDateString('es-VE', {
                      day: 'numeric',
                      month: 'short',
                      year: 'numeric',
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </td>
                  <td className="px-4 py-3 text-sm">
                    <span className={`inline-flex items-center px-2 py-1 rounded-full text-xs font-semibold ${TIPO_COLORS[reporte.tipo]}`}>
                      {TIPO_LABELS[reporte.tipo]}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-sm">
                    <span className={`inline-flex items-center px-2 py-1 rounded-full text-xs font-semibold ${ESTADO_COLORS[reporte.estado]}`}>
                      {ESTADO_LABELS[reporte.estado]}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-sm font-medium text-gray-900">
                    {reporte.asunto}
                  </td>
                  <td className="px-4 py-3 text-sm text-gray-600">
                    {reporte.usuario_nombre || 'Anónimo / Público'}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="flex items-center justify-end gap-2">
                      <button
                        onClick={() =>
                          handleActualizarEstado(reporte.id_buzon, 'EN_REVISION')
                        }
                        disabled={reporte.estado === 'EN_REVISION'}
                        className="p-2 text-blue-600 hover:text-blue-800 disabled:opacity-50"
                        title="Marcar como En Revisión"
                      >
                        <Edit3 className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() =>
                          handleActualizarEstado(reporte.id_buzon, 'RESUELTO')
                        }
                        disabled={reporte.estado === 'RESUELTO'}
                        className="p-2 text-green-600 hover:text-green-800 disabled:opacity-50"
                        title="Marcar como Resuelto"
                      >
                        <CheckCircle2 className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => handleEliminar(reporte.id_buzon)}
                        disabled={eliminando === reporte.id_buzon}
                        className="p-2 text-red-600 hover:text-red-800 disabled:opacity-50"
                        title="Eliminar reporte"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
