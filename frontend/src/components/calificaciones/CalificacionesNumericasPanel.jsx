import { useEffect, useState } from 'react';
import { FileDown, FileText, Save, X } from 'lucide-react';
import { toast } from 'react-toastify';
import axiosInstance from '../../api/axiosInstance';
import {
  descargarBoletaWord,
  getBoletaConsolidada,
  getCalificacionesNumericas,
  getMaterias,
  guardarLoteNumerico,
} from '../../api/calificacionesNumericas';
import { downloadFile } from '../../utils/downloadFile';

/**
 * CalificacionesNumericasPanel - Planilla numérica (escala 1–20) para Media General.
 */
export default function CalificacionesNumericasPanel({ gradoId, seccionId }) {
  const [grupo, setGrupo] = useState(null);
  const [materias, setMaterias] = useState([]);
  const [alumnos, setAlumnos] = useState([]);
  const [materiaId, setMateriaId] = useState('');
  const [lapso, setLapso] = useState('1');
  const [notasInput, setNotasInput] = useState({});
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);

  const [boletaModal, setBoletaModal] = useState(null);
  const [loadingBoleta, setLoadingBoleta] = useState(false);
  const [downloadingWord, setDownloadingWord] = useState(false);

  // Resolver grupo activo y cargar materias + alumnos
  useEffect(() => {
    const cargarBase = async () => {
      if (!gradoId || !seccionId) {
        setGrupo(null);
        setAlumnos([]);
        return;
      }
      setLoading(true);
      try {
        const [gruposResp, materiasResp] = await Promise.all([
          axiosInstance.get('/academico/grupos/', {
            params: { grado: gradoId, seccion: seccionId },
          }),
          getMaterias(gradoId),
        ]);
        const gruposList = gruposResp.data.results || gruposResp.data || [];
        const grupoEncontrado = gruposList[0] || null;
        setGrupo(grupoEncontrado);

        const materiasList = materiasResp.data.results || materiasResp.data || [];
        setMaterias(materiasList);
        if (materiasList.length > 0) {
          setMateriaId((prev) => prev || String(materiasList[0].id_materia));
        }

        if (grupoEncontrado) {
          const inscResp = await axiosInstance.get('/academico/inscripciones/', {
            params: {
              grupo: grupoEncontrado.id_grupo,
              estado_inscripcion: 'Activa',
            },
          });
          const inscList = inscResp.data.results || inscResp.data || [];
          const alumnosList = inscList
            .map((item) => item.alumno_detalle || item.alumno_info || item)
            .filter(Boolean);

          // Fallback si inscripciones solo devuelve id de alumno
          if (alumnosList.length > 0 && !alumnosList[0].primer_nombre) {
            const alResp = await axiosInstance.get('/academico/alumnos/', {
              params: { grado: gradoId, seccion: seccionId },
            });
            setAlumnos(alResp.data.results || alResp.data || []);
          } else {
            setAlumnos(alumnosList);
          }
        } else {
          setAlumnos([]);
        }
      } catch {
        toast.error('No se pudieron cargar los datos de Media General.');
      } finally {
        setLoading(false);
      }
    };
    cargarBase();
  }, [gradoId, seccionId]);

  // Cargar notas existentes al cambiar grupo, materia o lapso
  useEffect(() => {
    const cargarNotas = async () => {
      if (!grupo?.id_grupo || !materiaId || !lapso) {
        setNotasInput({});
        return;
      }
      try {
        const { data } = await getCalificacionesNumericas({
          grupo: grupo.id_grupo,
          materia: materiaId,
          lapso,
        });
        const lista = data.results || data || [];
        const mapa = {};
        lista.forEach((item) => {
          mapa[item.alumno] = String(item.nota);
        });
        setNotasInput(mapa);
      } catch {
        setNotasInput({});
      }
    };
    cargarNotas();
  }, [grupo, materiaId, lapso]);

  const handleNotaChange = (alumnoId, valor) => {
    setNotasInput((prev) => ({ ...prev, [alumnoId]: valor }));
  };

  const handleGuardar = async () => {
    if (!grupo?.id_grupo || !materiaId) {
      toast.error('Seleccione un grupo y una materia.');
      return;
    }

    const notas = [];
    for (const al of alumnos) {
      const raw = notasInput[al.id_alumno];
      if (raw === undefined || raw === '') {
        continue;
      }
      const num = Number(raw);
      if (Number.isNaN(num) || num < 1 || num > 20) {
        toast.error(
          `La nota de ${al.primer_nombre} ${al.primer_apellido} debe estar entre 1 y 20.`,
        );
        return;
      }
      notas.push({ alumno_id: al.id_alumno, nota: num.toFixed(2) });
    }

    if (notas.length === 0) {
      toast.info('Ingrese al menos una calificación para guardar.');
      return;
    }

    setSaving(true);
    try {
      const { data } = await guardarLoteNumerico({
        grupo_id: grupo.id_grupo,
        materia_id: Number(materiaId),
        lapso: Number(lapso),
        notas,
      });
      toast.success(
        `Calificaciones guardadas (${data.creados} creadas, ${data.actualizados} actualizadas).`,
      );
    } catch (error) {
      toast.error(
        error.response?.data?.detail || 'No se pudieron guardar las calificaciones.',
      );
    } finally {
      setSaving(false);
    }
  };

  const handleAbrirBoleta = async (alumno) => {
    if (!grupo?.id_grupo) {
      return;
    }
    setLoadingBoleta(true);
    try {
      const { data } = await getBoletaConsolidada(alumno.id_alumno, grupo.id_grupo);
      setBoletaModal(data);
    } catch {
      toast.error('No se pudo cargar la boleta consolidada.');
    } finally {
      setLoadingBoleta(false);
    }
  };

  const handleDescargarWord = async () => {
    if (!boletaModal?.alumno?.id_alumno || !boletaModal?.grupo?.id_grupo) {
      return;
    }
    setDownloadingWord(true);
    try {
      const response = await descargarBoletaWord(
        boletaModal.alumno.id_alumno,
        boletaModal.grupo.id_grupo,
      );
      const cedula = (
        boletaModal.alumno.numero_documento_identidad
        || boletaModal.alumno.cedula_escolar
        || boletaModal.alumno.id_alumno
      )
        .toString()
        .replace(/[^A-Za-z0-9_-]/g, '_');
      await downloadFile(response, `Boleta_Consolidada_${cedula}.docx`);
    } catch {
      toast.error('No se pudo descargar la boleta en Word.');
    } finally {
      setDownloadingWord(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="bg-white border border-gray-200 rounded-xl p-6">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 flex-1">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">
                Materia (Media General)
              </label>
              <select
                value={materiaId}
                onChange={(e) => setMateriaId(e.target.value)}
                className="select-field"
              >
                <option value="">Seleccionar materia</option>
                {materias.map((m) => (
                  <option key={m.id_materia} value={m.id_materia}>
                    {m.nombre}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">
                Lapso
              </label>
              <select
                value={lapso}
                onChange={(e) => setLapso(e.target.value)}
                className="select-field"
              >
                <option value="1">1er Lapso</option>
                <option value="2">2do Lapso</option>
                <option value="3">3er Lapso</option>
              </select>
            </div>
          </div>

          <button
            type="button"
            onClick={handleGuardar}
            disabled={saving || loading || !grupo || !materiaId}
            className="inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-semibold text-white bg-[#0284C7] hover:bg-sky-700 disabled:opacity-50 rounded-lg transition-colors"
          >
            <Save className="w-4 h-4" />
            {saving ? 'Guardando...' : 'Guardar Calificaciones'}
          </button>
        </div>
      </div>

      <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
        <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-gray-900 uppercase tracking-wider">
            Planilla Numérica 1–20 ({alumnos.length} alumnos)
          </h3>
          <span className="text-xs text-gray-500">
            Mínimo aprobatorio: 10 pts (redondeo oficial .5)
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-600 uppercase">
                  Estudiante
                </th>
                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-600 uppercase">
                  Documento
                </th>
                <th className="px-4 py-3 text-center text-xs font-semibold text-gray-600 uppercase">
                  Nota (1–20)
                </th>
                <th className="px-4 py-3 text-center text-xs font-semibold text-gray-600 uppercase">
                  Estado en vivo
                </th>
                <th className="px-4 py-3 text-right text-xs font-semibold text-gray-600 uppercase">
                  Boleta
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200 bg-white">
              {loading ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-sm text-gray-500">
                    Cargando planilla numérica...
                  </td>
                </tr>
              ) : alumnos.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-sm text-gray-500">
                    No hay alumnos inscritos en este grupo.
                  </td>
                </tr>
              ) : (
                alumnos.map((al) => {
                  const val = notasInput[al.id_alumno] ?? '';
                  const num = val !== '' ? Number(val) : null;
                  const valido = num !== null && !Number.isNaN(num) && num >= 1 && num <= 20;
                  const aprobado = valido && Math.round(num) >= 10;

                  return (
                    <tr key={al.id_alumno} className="hover:bg-gray-50">
                      <td className="px-4 py-3 text-sm font-medium text-gray-900">
                        {al.primer_apellido} {al.primer_nombre}
                      </td>
                      <td className="px-4 py-3 text-sm text-gray-600">
                        {al.numero_documento_identidad || al.cedula_escolar || '—'}
                      </td>
                      <td className="px-4 py-3 text-center">
                        <input
                          type="number"
                          min={1}
                          max={20}
                          step="0.5"
                          value={val}
                          onChange={(e) => handleNotaChange(al.id_alumno, e.target.value)}
                          placeholder="—"
                          className="w-24 px-2.5 py-1.5 text-center text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                        />
                      </td>
                      <td className="px-4 py-3 text-center">
                        {val === '' ? (
                          <span className="inline-flex px-2.5 py-0.5 text-xs font-medium rounded-full bg-gray-100 text-gray-600">
                            Pendiente
                          </span>
                        ) : !valido ? (
                          <span className="inline-flex px-2.5 py-0.5 text-xs font-medium rounded-full bg-amber-100 text-amber-800">
                            Fuera de rango
                          </span>
                        ) : aprobado ? (
                          <span className="inline-flex px-2.5 py-0.5 text-xs font-semibold rounded-full bg-emerald-100 text-emerald-700">
                            Aprobado
                          </span>
                        ) : (
                          <span className="inline-flex px-2.5 py-0.5 text-xs font-semibold rounded-full bg-red-100 text-red-700">
                            Aplazado
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          onClick={() => handleAbrirBoleta(al)}
                          disabled={loadingBoleta}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-[#0284C7] bg-sky-50 hover:bg-sky-100 rounded-md transition-colors"
                        >
                          <FileText className="w-3.5 h-3.5" />
                          Boleta Consolidada
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Modal Boleta Consolidada */}
      {boletaModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm">
          <div className="w-full max-w-4xl max-h-[90vh] overflow-y-auto bg-white rounded-xl shadow-xl border border-slate-200">
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200">
              <div>
                <h2 className="text-lg font-bold text-slate-900">
                  Boleta Consolidada — {boletaModal.alumno?.nombre_completo}
                </h2>
                <p className="text-xs text-slate-500">
                  {boletaModal.grupo?.grado} &apos;{boletaModal.grupo?.seccion}&apos; ·{' '}
                  {boletaModal.grupo?.periodo}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleDescargarWord}
                  disabled={downloadingWord}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold text-white bg-[#0284C7] hover:bg-sky-700 disabled:opacity-50 rounded-lg"
                >
                  <FileDown className="w-4 h-4" />
                  {downloadingWord ? 'Generando...' : 'Descargar Word (.docx)'}
                </button>
                <button
                  type="button"
                  onClick={() => setBoletaModal(null)}
                  className="p-1.5 text-slate-400 hover:text-slate-600 rounded-md"
                  aria-label="Cerrar boleta"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
            </div>

            <div className="p-6">
              <div className="overflow-x-auto border border-slate-200 rounded-lg">
                <table className="min-w-full divide-y divide-slate-200 text-sm">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="px-3 py-2.5 text-left text-xs font-semibold text-slate-600">
                        Área de Formación / Materia
                      </th>
                      <th className="px-3 py-2.5 text-center text-xs font-semibold text-slate-600">
                        1er Lapso
                      </th>
                      <th className="px-3 py-2.5 text-center text-xs font-semibold text-slate-600">
                        2do Lapso
                      </th>
                      <th className="px-3 py-2.5 text-center text-xs font-semibold text-slate-600">
                        3er Lapso
                      </th>
                      <th className="px-3 py-2.5 text-center text-xs font-semibold text-slate-600">
                        Definitiva
                      </th>
                      <th className="px-3 py-2.5 text-center text-xs font-semibold text-slate-600">
                        Condición
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 bg-white">
                    {(boletaModal.materias || []).map((m) => (
                      <tr key={m.id_materia}>
                        <td className="px-3 py-2 font-medium text-slate-900">{m.nombre}</td>
                        <td className="px-3 py-2 text-center text-slate-600">
                          {m.lapso_1 ?? '—'}
                        </td>
                        <td className="px-3 py-2 text-center text-slate-600">
                          {m.lapso_2 ?? '—'}
                        </td>
                        <td className="px-3 py-2 text-center text-slate-600">
                          {m.lapso_3 ?? '—'}
                        </td>
                        <td className="px-3 py-2 text-center font-bold text-slate-900">
                          {m.definitiva_redondeada ?? '—'}
                        </td>
                        <td className="px-3 py-2 text-center">
                          {m.definitiva_redondeada === null ? (
                            <span className="text-xs text-slate-400">Pendiente</span>
                          ) : m.aprobado ? (
                            <span className="inline-flex px-2 py-0.5 text-xs font-semibold rounded-full bg-emerald-100 text-emerald-700">
                              Aprobado
                            </span>
                          ) : (
                            <span className="inline-flex px-2 py-0.5 text-xs font-semibold rounded-full bg-red-100 text-red-700">
                              Aplazado
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="mt-4 flex justify-end">
                <div className="px-4 py-2 rounded-lg bg-sky-50 border border-sky-200 text-sm font-semibold text-slate-900">
                  Promedio General:{' '}
                  <span className="text-[#0284C7]">
                    {boletaModal.promedio_general ?? '—'}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
