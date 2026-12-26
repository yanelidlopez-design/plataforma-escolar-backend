import { useState, useEffect } from 'react';
import {
  FileDown,
  FileSpreadsheet,
  FileText,
  GraduationCap,
  Save,
  RotateCcw,
  Plus,
  Trash2,
  Globe,
} from 'lucide-react';
import { toast } from 'react-toastify';
import { downloadFile } from '../../utils/downloadFile';
import {
  getEvaluacionesCualitativas,
  guardarEvaluacionesCualitativas,
  crearCriterioCualitativo,
  retirarCriterioCualitativo,
  exportarBoletaCualitativa,
} from '../../api/calificaciones';
import axiosInstance from '../../api/axiosInstance';
import ConstanciaProcesionModal from './ConstanciaProcesionModal';
import CalificacionesNumericasPanel from './CalificacionesNumericasPanel';

const esGradoMediaGeneral = (grado) => {
  if (!grado) {
    return false;
  }
  if (typeof grado.orden === 'number' && grado.orden >= 10) {
    return true;
  }
  const nombre = (grado.nombre_grado || '').toLowerCase();
  return (
    nombre.includes('7mo')
    || nombre.includes('8vo')
    || nombre.includes('9no')
    || nombre.includes('diversificado')
    || nombre.includes('año')
    || nombre.includes('media general')
  );
};

const INDICADORES_CUALITATIVOS = [
  { codigo: 'L', nombre: 'Logrado' },
  { codigo: 'PM', nombre: 'Por mejorar' },
  { codigo: 'PL', nombre: 'Plenamente logrado' },
  { codigo: 'EP', nombre: 'En proceso' },
  { codigo: 'I', nombre: 'Inicio' },
];

/**
 * CalificacionesList - Carga de notas por periodo/lapso.
 * Tabla de evaluaciones cualitativas por alumno y criterio.
 */
export default function CalificacionesList() {
  const [filtros, setFiltros] = useState({
    id_periodo: '',
    id_grado: '',
    id_seccion: '',
  });
  const [periodos, setPeriodos] = useState([]);
  const [grados, setGrados] = useState([]);
  const [secciones, setSecciones] = useState([]);
  const [criterios, setCriterios] = useState([]);
  const [alumnos, setAlumnos] = useState([]);
  const [notas, setNotas] = useState({});
  const [nivelEducativo, setNivelEducativo] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savingCriterio, setSavingCriterio] = useState(false);
  const [nuevoCriterio, setNuevoCriterio] = useState('');
  const [descargasBoleta, setDescargasBoleta] = useState({});
  const [constanciaModalOpen, setConstanciaModalOpen] = useState(false);
  const [alumnoSeleccionado, setAlumnoSeleccionado] = useState(null);
  const [constanciasEstado, setConstanciasEstado] = useState({}); // alumnoId -> 'Pendiente' | 'Completado'

  // Cargar catálogos para seleccionar el período y el grupo.
  useEffect(() => {
    const cargarCatalogo = async () => {
      try {
        const [pResp, gResp, sResp] = await Promise.all([
          axiosInstance.get('/academico/periodos-calificacion/'),
          axiosInstance.get('/core/grados/'),
          axiosInstance.get('/core/secciones/'),
        ]);
        setPeriodos(pResp.data.results || pResp.data || []);
        setGrados(gResp.data.results || gResp.data || []);
        setSecciones(sResp.data.results || sResp.data || []);
      } catch (error) {
        console.error('Error al cargar catálogos:', error);
      }
    };
    cargarCatalogo();
  }, []);

  // Cargar alumnos y notas según filtros
  const gradoActual = grados.find((g) => String(g.id_grado) === String(filtros.id_grado));
  const esMediaGeneral = esGradoMediaGeneral(gradoActual);

  const cargarCalificaciones = async () => {
    const modoProsecucion = filtros.id_periodo === 'constancia_prosecucion';

    if (esMediaGeneral) {
      setAlumnos([]);
      setNotas({});
      setCriterios([]);
      setNivelEducativo('');
      setError('');
      return;
    }

    if (!filtros.id_periodo || !filtros.id_grado || !filtros.id_seccion) {
      setAlumnos([]);
      setNotas({});
      setCriterios([]);
      setNivelEducativo('');
      setError('');
      return;
    }
    setLoading(true);
    setError('');
    try {
      if (modoProsecucion) {
        // Modo Constancia de Prosecución: cargar solo alumnos del grado/sección
        // sin consultar criterios de evaluación tradicionales.
        const { data } = await axiosInstance.get('/academico/alumnos/', {
          params: { grado: filtros.id_grado, seccion: filtros.id_seccion },
        });
        const alumnosList = data.results || data || [];
        setAlumnos(alumnosList);
        setCriterios([]);
        setNivelEducativo('');
        setNotas({});
        // Inicializar estado de constancias de prosecución como Pendiente
        const estadoInicial = {};
        alumnosList.forEach((a) => {
          estadoInicial[a.id_alumno] = 'Pendiente';
        });
        setConstanciasEstado(estadoInicial);
      } else {
        // Modo tradicional de calificaciones por criterios/lapso.
        const params = {
          id_periodo: filtros.id_periodo,
          id_grado: filtros.id_grado,
          id_seccion: filtros.id_seccion,
        };
        const { data } = await getEvaluacionesCualitativas(params);
        const notasIndex = {};
        data.alumnos.forEach((alumno) => {
          alumno.evaluaciones.forEach((evaluacion) => {
            notasIndex[`${alumno.id_alumno}-${evaluacion.id_criterio}`] = {
              indicador: evaluacion.indicador,
              sugerencias: evaluacion.sugerencias,
            };
          });
        });

        setNivelEducativo(data.nivel_educativo);
        setCriterios(data.criterios);
        setAlumnos(data.alumnos);
        setNotas(notasIndex);
        // Inicializar estado de constancias de prosecución como Pendiente
        const estadoInicial = {};
        data.alumnos.forEach((a) => {
          estadoInicial[a.id_alumno] = 'Pendiente';
        });
        setConstanciasEstado(estadoInicial);
      }
    } catch (error) {
      console.error('Error al cargar calificaciones:', error);
      setAlumnos([]);
      setNotas({});
      setCriterios([]);
      setNivelEducativo('');
      setError(error.response?.data?.detail || 'No se pudieron cargar las calificaciones.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    cargarCalificaciones();
  }, [filtros]);

  const handleCambiarNota = (idAlumno, idCriterio, valor) => {
    const clave = `${idAlumno}-${idCriterio}`;
    setNotas((prev) => ({ ...prev, [clave]: valor }));
  };

  const handleGuardar = async () => {
    setSaving(true);
    setError('');
    try {
      const alumnosEvaluaciones = alumnos.map((alumno) => ({
        id_alumno: alumno.id_alumno,
        evaluaciones: criterios
          .map((criterio) => ({
            id_criterio: criterio.id,
            indicador: notas[`${alumno.id_alumno}-${criterio.id}`]?.indicador,
            sugerencias: notas[`${alumno.id_alumno}-${criterio.id}`]?.sugerencias,
          }))
          .filter((evaluacion) => evaluacion.indicador || evaluacion.sugerencias?.trim()),
      }));
      await guardarEvaluacionesCualitativas({
        id_periodo: Number(filtros.id_periodo),
        id_grado: Number(filtros.id_grado),
        id_seccion: Number(filtros.id_seccion),
        alumnos_evaluaciones: alumnosEvaluaciones,
      });
      alert('Calificaciones y sugerencias guardadas exitosamente.');
      cargarCalificaciones();
    } catch (error) {
      console.error('Error al guardar calificaciones:', error);
      setError(error.response?.data?.detail || 'No se pudieron guardar las calificaciones.');
    } finally {
      setSaving(false);
    }
  };

  const handleConstanciaGuardada = (idAlumno) => {
    setConstanciasEstado((prev) => ({
      ...prev,
      [idAlumno]: 'Completado',
    }));
  };

  const handleAgregarCriterio = async (event) => {
    event.preventDefault();
    setSavingCriterio(true);
    setError('');
    try {
      await crearCriterioCualitativo({
        descripcion_criterio: nuevoCriterio,
        ...filtros,
      });
      setNuevoCriterio('');
      await cargarCalificaciones();
    } catch (error) {
      setError(error.response?.data?.detail || 'No se pudo agregar el criterio.');
    } finally {
      setSavingCriterio(false);
    }
  };

  const handleRetirarCriterio = async (criterio) => {
    if (!window.confirm(`¿Retirar "${criterio.descripcion_criterio}" de este período?`)) {
      return;
    }
    setError('');
    try {
      await retirarCriterioCualitativo({
        ...filtros,
        id_criterio: criterio.id,
      });
      await cargarCalificaciones();
    } catch (error) {
      setError(error.response?.data?.detail || 'No se pudo retirar el criterio.');
    }
  };

  const handleDescargarBoleta = async (alumno, formato) => {
    const clave = `${alumno.id_alumno}-${formato}`;
    setDescargasBoleta((prev) => ({ ...prev, [clave]: true }));
    setError('');
    try {
      const response = await exportarBoletaCualitativa(
        formato,
        alumno.id_alumno,
        filtros.id_periodo,
      );
      const cedula = (alumno.cedula_escolar || alumno.numero_documento_identidad || alumno.id_alumno)
        .toString()
        .replace(/[^A-Za-z0-9_-]/g, '_');
      const periodoSeleccionado = periodos.find(
        (p) => String(p.id) === String(filtros.id_periodo),
      );
      const numeroLapso = periodoSeleccionado?.numero_periodo || filtros.id_periodo;
      const ext = formato === 'pdf' ? 'pdf' : 'docx';
      const nombreDescarga =
        ext === 'docx'
          ? `Boleta_${cedula}_Lapso${numeroLapso}.docx`
          : `Boleta_${cedula}.pdf`;
      await downloadFile(response, nombreDescarga);
    } catch (exportError) {
      console.error(`Error al exportar boleta ${formato}:`, exportError);
      let mensaje = exportError.message || 'No se pudo descargar la boleta.';
      if (exportError.response?.data instanceof Blob) {
        try {
          const detalle = JSON.parse(await exportError.response.data.text());
          mensaje = detalle.detail || detalle.error || mensaje;
        } catch (parseError) {
          console.error('No se pudo leer el error devuelto por la exportación:', parseError);
        }
      } else {
        mensaje = exportError.response?.data?.detail || exportError.response?.data?.error || mensaje;
      }
      setError(mensaje);
      toast.error(mensaje);
    } finally {
      setDescargasBoleta((prev) => ({ ...prev, [clave]: false }));
    }
  };

  const filtrosCompletos = Boolean(
    filtros.id_periodo && filtros.id_grado && filtros.id_seccion,
  );
  const modoProsecucion = filtros.id_periodo === 'constancia_prosecucion';
  const tieneDatosParaGuardar = Object.values(notas).some(
    (nota) => nota.indicador || nota.sugerencias?.trim(),
  );
  const administradorCriterios = filtrosCompletos && filtros.id_periodo !== 'constancia_prosecucion' && nivelEducativo !== 'INICIAL' ? (
    <section className="bg-white border border-gray-200 rounded-xl p-6 space-y-4">
      <div>
        <h3 className="text-sm font-semibold text-gray-900">Criterios de este período y sección</h3>
        <p className="text-xs text-gray-500 mt-1">
          Los criterios se configuran por grado, sección y lapso. Los ya calificados no se pueden retirar.
        </p>
      </div>
      {criterios.length > 0 && (
        <ul className="divide-y divide-gray-100 border border-gray-100 rounded-lg">
          {criterios.map((criterio) => (
            <li key={criterio.id} className="flex items-center justify-between gap-4 px-4 py-3">
              <span className="text-sm text-gray-700">{criterio.descripcion_criterio}</span>
              <button
                type="button"
                onClick={() => handleRetirarCriterio(criterio)}
                className="text-red-600 hover:text-red-800"
                aria-label={`Retirar criterio ${criterio.descripcion_criterio} de este período`}
                title="Retirar de este período"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={handleAgregarCriterio} className="flex flex-col md:flex-row gap-3">
        <input
          required
          maxLength={255}
          value={nuevoCriterio}
          onChange={(event) => setNuevoCriterio(event.target.value)}
          placeholder="Descripción del criterio"
          aria-label="Descripción del criterio"
          className="input-field md:flex-1"
        />
        <button
          type="submit"
          disabled={savingCriterio || loading}
          className="btn-secondary flex items-center justify-center gap-2"
        >
          <Plus className="w-4 h-4" /> Agregar criterio
        </button>
      </form>
    </section>
  ) : null;

  return (
    <div className="space-y-6">
      {/* Encabezado */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-gray-900 flex items-center gap-2">
            <GraduationCap className="w-5 h-5" /> Calificaciones
          </h2>
          <p className="text-sm text-gray-500">
            Carga de notas por periodo/lapso por alumno y criterio de evaluación.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={cargarCalificaciones}
            disabled={loading || !filtrosCompletos}
            className="btn-secondary flex items-center gap-2"
          >
            <RotateCcw className="w-4 h-4" /> Actualizar
          </button>
          <button
            onClick={handleGuardar}
            disabled={saving || loading || !tieneDatosParaGuardar || nivelEducativo === 'INICIAL'}
            className="btn-primary flex items-center gap-2"
          >
            <Save className="w-4 h-4" /> Guardar Notas
          </button>
          <button
            onClick={() => {
              setAlumnoSeleccionado(null);
              setConstanciaModalOpen(true);
            }}
            className="btn-secondary flex items-center gap-2 bg-indigo-600 hover:bg-indigo-700"
          >
            <Globe className="w-4 h-4" /> Configurar Institución / Prosecución
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error}
        </div>
      )}
      {administradorCriterios}

      {/* Filtros */}
      <div className="bg-white border border-gray-200 rounded-xl p-6">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Periodo / Lapso</label>
            <select
              value={filtros.id_periodo}
              onChange={(e) => setFiltros({ ...filtros, id_periodo: e.target.value })}
              className="select-field"
            >
              <option value="">Seleccionar periodo</option>
              <option value="constancia_prosecucion">Constancia de Prosecución (Final)</option>
              {periodos.map((p) => (
                <option key={p.id_periodo || p.id} value={p.id_periodo || p.id}>
                  {p.nombre_periodo || p.codigo_periodo || `Periodo ${p.id_periodo || p.id}`}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Grado</label>
            <select
              value={filtros.id_grado}
              onChange={(e) => setFiltros({ ...filtros, id_grado: e.target.value, id_seccion: '' })}
              className="select-field"
            >
              <option value="">Seleccionar grado</option>
              {grados.map((g) => (
                <option key={g.id_grado} value={g.id_grado}>{g.nombre_grado}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Sección</label>
            <select
              value={filtros.id_seccion}
              onChange={(e) => setFiltros({ ...filtros, id_seccion: e.target.value })}
              className="select-field"
            >
              <option value="">Seleccionar sección</option>
              {secciones.map((s) => (
                <option key={s.id_seccion} value={s.id_seccion}>{s.nombre_seccion}</option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {esMediaGeneral && filtros.id_grado && filtros.id_seccion ? (
        <CalificacionesNumericasPanel
          gradoId={filtros.id_grado}
          seccionId={filtros.id_seccion}
        />
      ) : filtrosCompletos && nivelEducativo === 'INICIAL' ? (
        <div className="rounded-lg border border-blue-200 bg-blue-50 p-4 text-sm text-blue-800">
          Educación Inicial se registra mediante informes descriptivos, según la escala pedagógica configurada.
        </div>
      ) : modoProsecucion ? (
      <>
        <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
          <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-gray-900 uppercase tracking-wider">
              Constancia de Prosecución ({alumnos.length} alumnos)
            </h3>
            <p className="text-xs text-gray-500">
              Grado {filtros.id_grado} - Sección {filtros.id_seccion}
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-gray-50 border-b border-gray-200 sticky top-0 z-10">
                <tr>
                  <th className="px-6 py-3 text-xs font-semibold text-gray-600 uppercase w-48">Alumno</th>
                  <th className="px-6 py-3 text-xs font-semibold text-gray-600 uppercase text-center">Cédula</th>
                  <th className="px-6 py-3 text-xs font-semibold text-gray-600 uppercase text-center w-40">Estado</th>
                  <th className="px-6 py-3 text-xs font-semibold text-gray-600 uppercase text-center w-40">Acción</th>
                  <th className="px-6 py-3 text-xs font-semibold text-gray-600 uppercase text-center w-40">PDF</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {alumnos.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-6 py-8 text-center text-gray-500">
                      No se encontraron alumnos para el grado y sección seleccionados.
                    </td>
                  </tr>
                ) : (
                  alumnos.map((alumno) => {
                    const nombreCompleto = [
                      alumno.primer_nombre,
                      alumno.segundo_nombre,
                      alumno.primer_apellido,
                      alumno.segundo_apellido,
                    ]
                      .filter(Boolean)
                      .join(' ');
                    const cedula = alumno.cedula_escolar || alumno.numero_documento_identidad || '—';
                    const estaCompletado = constanciasEstado[alumno.id_alumno] === 'Completado';

                    return (
                      <tr key={alumno.id_alumno} className="hover:bg-gray-50 transition-colors">
                        <td className="px-6 py-4 text-sm text-gray-900 font-medium">{nombreCompleto}</td>
                        <td className="px-6 py-4 text-sm text-gray-600 text-center">{cedula}</td>
                        <td className="px-6 py-4 text-sm text-center">
                          <span className={`inline-flex items-center gap-1 px-2 py-1 rounded text-xs font-medium ${estaCompletado ? 'bg-green-50 border border-green-200 text-green-700' : 'bg-amber-50 border border-amber-200 text-amber-700'}`}>
                            {estaCompletado ? 'Completado' : 'Pendiente'}
                          </span>
                        </td>
                        <td className="px-6 py-4 text-center">
                          <button
                            type="button"
                            onClick={() => {
                              setAlumnoSeleccionado(alumno);
                              setConstanciaModalOpen(true);
                            }}
                            disabled={loading}
                            className={`flex items-center justify-center gap-1 px-3 py-2 rounded text-sm border ${estaCompletado ? 'bg-green-50 border-green-200 text-green-700 hover:bg-green-100' : 'bg-indigo-50 border-indigo-200 text-indigo-700 hover:bg-indigo-100'}`}
                            title={`Llenar Constancia de Prosecución - ${nombreCompleto}`}
                          >
                            {estaCompletado ? (
                              <span className="flex items-center gap-1"><span>✓</span> Editar</span>
                            ) : (
                              <span className="flex items-center gap-1"><GraduationCap className="h-3.5 w-3.5" /> Llenar</span>
                            )}
                          </button>
                        </td>
                        <td className="px-6 py-4 text-center">
                          {estaCompletado ? (
                            <button
                              type="button"
                              onClick={() => {
                                setAlumnoSeleccionado(alumno);
                                setConstanciaModalOpen(true);
                              }}
                              className="flex items-center justify-center gap-1 px-3 py-2 rounded text-sm bg-green-600 text-white border border-transparent hover:bg-green-700"
                              title={`Descargar PDF de ${nombreCompleto}`}
                            >
                              <FileDown className="h-3.5 w-3.5" />
                            </button>
                          ) : (
                            <span className="text-xs text-gray-400">—</span>
                          )}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
        {alumnos.length > 0 && (
          <div className="mt-4 text-sm text-gray-500 text-center">
            Seleccione un alumno para llenar o editar su constancia de prosecución.
          </div>
        )}
      </>
      ) : filtrosCompletos && criterios.length > 0 ? (
      <>
      {/* Tabla estructurada de calificaciones */}
      <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
        <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-gray-900 uppercase tracking-wider">
            Registro de Notas ({alumnos.length} alumnos)
          </h3>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead className="bg-gray-50 border-b border-gray-200 sticky top-0 z-10">
              <tr>
                <th className="px-6 py-3 text-xs font-semibold text-gray-600 uppercase w-48">Alumno</th>
                <th className="px-6 py-3 text-xs font-semibold text-gray-600 uppercase text-center">Cédula</th>
                <th className="px-6 py-3 text-xs font-semibold text-gray-600 uppercase text-center">Boleta</th>
                <th className="px-6 py-3 text-xs font-semibold text-gray-600 uppercase text-center w-40">Constancia Prosecución</th>
                {criterios.map((criterio) => (
                  <th
                    key={criterio.id}
                    className="px-4 py-3 text-xs font-semibold text-gray-600 uppercase text-center min-w-48"
                  >
                    {criterio.descripcion_criterio}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200">
              {loading ? (
                <tr>
                  <td colSpan={criterios.length + 4} className="px-6 py-8 text-center text-gray-500">
                    Cargando alumnos y notas...
                  </td>
                </tr>
              ) : alumnos.length === 0 ? (
                <tr>
                  <td colSpan={criterios.length + 4} className="px-6 py-8 text-center text-gray-500">
                    No se encontraron alumnos para los filtros seleccionados.
                  </td>
                </tr>
              ) : (
                alumnos.map((alumno) => {
                  const nombreCompleto = [
                    alumno.primer_nombre,
                    alumno.segundo_nombre,
                    alumno.primer_apellido,
                    alumno.segundo_apellido,
                  ]
                    .filter(Boolean)
                    .join(' ');
                  const cedula = alumno.cedula_escolar || '—';

                  return (
                    <tr key={alumno.id_alumno} className="hover:bg-gray-50 transition-colors">
                      <td className="px-6 py-4 text-sm text-gray-900 font-medium">{nombreCompleto}</td>
                      <td className="px-6 py-4 text-sm text-gray-600 text-center">{cedula}</td>
                      <td className="px-4 py-4 text-center">
                        <div className="flex justify-center gap-2">
                          <button
                            type="button"
                            onClick={() => handleDescargarBoleta(alumno, 'docx')}
                            disabled={descargasBoleta[`${alumno.id_alumno}-docx`]}
                            className="inline-flex items-center gap-1 rounded-md px-2.5 py-1.5 text-xs font-medium text-blue-700 bg-blue-50 hover:bg-blue-100 disabled:opacity-50"
                            title="Descargar Boleta (Word)"
                            aria-label={`Descargar Boleta (Word) de ${nombreCompleto}`}
                          >
                            <FileText className="h-4 w-4" />
                            <span>Word</span>
                          </button>
                          <button
                            onClick={() => {
                              setAlumnoSeleccionado(alumno);
                              setConstanciaModalOpen(true);
                            }}
                            title="Constancia de Prosecución"
                            aria-label={`Constancia de Prosecución de ${nombreCompleto}`}
                            className="rounded-md p-2 text-indigo-600 hover:bg-indigo-50"
                          >
                            <GraduationCap className="h-4 w-4" />
                          </button>
                        </div>
                      </td>
                      <td className="px-4 py-4 text-center">
                        <button
                          type="button"
                          onClick={() => {
                            setAlumnoSeleccionado(alumno);
                            setConstanciaModalOpen(true);
                          }}
                          disabled={loading}
                          className={`flex items-center justify-center gap-1 px-3 py-2 rounded text-sm border ${
                            constanciasEstado[alumno.id_alumno] === 'Completado'
                              ? 'bg-green-50 border-green-200 text-green-700 hover:bg-green-100'
                              : 'bg-indigo-50 border-indigo-200 text-indigo-700 hover:bg-indigo-100'
                          }`}
                          title={`Constancia de Prosecución - ${nombreCompleto}`}
                          aria-label={`Llenar Constancia de Prosecución de ${nombreCompleto}`}
                        >
                          {constanciasEstado[alumno.id_alumno] === 'Completado' ? (
                            <span className="flex items-center gap-1">
                              <span>✓</span> Completado
                            </span>
                          ) : (
                            <span className="flex items-center gap-1">
                              <GraduationCap className="h-3.5 w-3.5" /> Llenar
                            </span>
                          )}
                        </button>
                        <span className="block mt-1 text-xs">
                          {constanciasEstado[alumno.id_alumno] === 'Completado'
                            ? 'Completado'
                            : 'Pendiente'
                        }</span>
                      </td>
                      {criterios.map((criterio) => (
                        <td
                          key={criterio.id}
                          className="px-4 py-4 text-center min-w-48"
                        >
                          <select
                            aria-label={`${criterio.descripcion_criterio} para ${nombreCompleto}`}
                            value={notas[`${alumno.id_alumno}-${criterio.id}`]?.indicador || ''}
                            onChange={(event) =>
                              handleCambiarNota(alumno.id_alumno, criterio.id, {
                                ...notas[`${alumno.id_alumno}-${criterio.id}`],
                                indicador: event.target.value,
                              })
                            }
                            className="select-field min-w-44"
                          >
                            <option value="">Seleccionar</option>
                            {INDICADORES_CUALITATIVOS.map((indicador) => (
                              <option key={indicador.codigo} value={indicador.codigo}>
                                {indicador.nombre}
                              </option>
                            ))}
                          </select>
                          <textarea
                            aria-label={`Sugerencia para ${criterio.descripcion_criterio} de ${nombreCompleto}`}
                            value={notas[`${alumno.id_alumno}-${criterio.id}`]?.sugerencias || ''}
                            onChange={(event) =>
                              handleCambiarNota(alumno.id_alumno, criterio.id, {
                                ...notas[`${alumno.id_alumno}-${criterio.id}`],
                                sugerencias: event.target.value,
                              })
                            }
                            placeholder="Sugerencia para la boleta"
                            rows={2}
                            maxLength={4000}
                            className="input-field mt-2 min-w-44 text-left text-xs"
                          />
                        </td>
                      ))}
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Nota informativa */}
      <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
        <div className="flex items-start gap-3">
          <FileText className="w-4 h-4 text-blue-600 mt-0.5" />
          <div className="text-sm text-blue-800">
            <p className="font-medium">Escala de calificación cualitativa:</p>
            <p className="text-blue-700">
              {INDICADORES_CUALITATIVOS.map((indicador) => `${indicador.nombre} (${indicador.codigo})`).join(' | ')}.
            </p>
          </div>
        </div>
        </div>
        </>
        ) : filtrosCompletos ? (
          <div className="bg-white border border-gray-200 rounded-xl p-6 text-center text-sm text-gray-500">
            No hay criterios de evaluación configurados para esta sección.
          </div>
        ) : null}

        <ConstanciaProcesionModal
          isOpen={constanciaModalOpen}
          onClose={() => setConstanciaModalOpen(false)}
          alumno={alumnoSeleccionado}
          onConstanciaGuardada={handleConstanciaGuardada}
        />
      </div>
  );
}
