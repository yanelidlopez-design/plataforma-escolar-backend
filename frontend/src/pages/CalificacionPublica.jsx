import { useState, useEffect, useMemo } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  Clock, Check, CheckCircle, AlertCircle, Users, Save, RotateCcw, School,
  ArrowLeft, FileText, ChevronRight, Search, Plus, X,
} from 'lucide-react';
import { toast } from 'react-toastify';
import UrlCerradaView from '../components/urlsExternas/UrlCerradaView';
import {
  validarTokenCalificacionPublica,
  obtenerEstudiantesCalificacionPublica,
  guardarCalificacionesPublica,
  crearCriterioPublico,
} from '../api/calificacionPublica';
import { clearStoredAuth } from '../utils/authSession';

const INDICADORES_VALIDOS = ['PL', 'L', 'PM', 'EP', 'I'];

const INDICADOR_LABELS = {
  PL: 'PL (Plenamente Logrado)',
  L: 'L (Logrado)',
  PM: 'PM (Por Mejorar)',
  EP: 'EP (En Proceso)',
  I: 'I (Iniciado)',
};

const INDICADOR_COLORS = {
  PL: 'bg-emerald-600 text-white',
  L: 'bg-blue-600 text-white',
  PM: 'bg-amber-500 text-white',
  EP: 'bg-orange-500 text-white',
  I: 'bg-rose-600 text-white',
};

export default function CalificacionPublica() {
  const { token } = useParams();
  const navigate = useNavigate();
  const tokenValue = token;

  const [verificando, setVerificando] = useState(true);
  const [enlaceConfig, setEnlaceConfig] = useState(null);
  const [errorValidacion, setErrorValidacion] = useState(null);

  const [gradosDisponibles, setGradosDisponibles] = useState([]);
  const [criteriosPorGrado, setCriteriosPorGrado] = useState([]);
  const [indicadoresValidos, setIndicadoresValidos] = useState([]);
  const [gradoSeleccionado, setGradoSeleccionado] = useState(null);
  const [seccionSeleccionada, setSeccionSeleccionada] = useState(null);
  const [lapsoSeleccionado, setLapsoSeleccionado] = useState(null);

  const [estudiantes, setEstudiantes] = useState([]);
  const [criteriosGrupoApi, setCriteriosGrupoApi] = useState(null);
  const [cargandoEstudiantes, setCargandoEstudiantes] = useState(false);
  const [evaluaciones, setEvaluaciones] = useState({});

  const [mostrarFormCriterio, setMostrarFormCriterio] = useState(false);
  const [nuevoCriterioMateria, setNuevoCriterioMateria] = useState('');
  const [nuevoCriterioDesc, setNuevoCriterioDesc] = useState('');
  const [creandoCriterio, setCreandoCriterio] = useState(false);

  const [guardando, setGuardando] = useState(false);
  const [guardadoExitoso, setGuardadoExitoso] = useState(false);
  const [resultadoGuardado, setResultadoGuardado] = useState(null);

  const [filtroNombre, setFiltroNombre] = useState('');

  useEffect(() => {
    let mounted = true;
    const verificarToken = async () => {
      try {
        setVerificando(true);
        const resp = await validarTokenCalificacionPublica(tokenValue);
        if (!mounted) return;
        setEnlaceConfig(resp.data);
        setGradosDisponibles(resp.data.grados_disponibles || []);
        setCriteriosPorGrado(resp.data.criterios_por_grado || []);
        setIndicadoresValidos(resp.data.indicadores_validos || INDICADORES_VALIDOS);
        if (resp.data.lapso_permitido) {
          setLapsoSeleccionado(resp.data.lapso_permitido);
        }
        setErrorValidacion(null);
      } catch (err) {
        if (!mounted) return;
        console.error('Error al verificar token de calificación pública:', err);
        setEnlaceConfig(null);
        setErrorValidacion(
          err.response?.data?.detail ||
            'El enlace de calificación pública no es válido o está cerrado.'
        );
      } finally {
        if (mounted) setVerificando(false);
      }
    };

    if (tokenValue) {
      verificarToken();
    } else {
      setVerificando(false);
      setErrorValidacion('Token de calificación pública no proporcionado.');
    }

    return () => { mounted = false; };
  }, [tokenValue]);

  useEffect(() => {
    if (!enlaceConfig || !enlaceConfig.activo) return;
    if (!gradoSeleccionado || !seccionSeleccionada) return;

    const lapso = lapsoSeleccionado || enlaceConfig.lapso_permitido;
    if (!lapso) return;

    let mounted = true;
    const cargarEstudiantes = async () => {
      try {
        setCargandoEstudiantes(true);
        const res = await obtenerEstudiantesCalificacionPublica(
          tokenValue,
          gradoSeleccionado.id_grado,
          seccionSeleccionada.id_seccion,
          lapso
        );
        if (!mounted) return;
        const listaEstudiantes = Array.isArray(res.data) ? res.data : res.data.estudiantes || [];
        setEstudiantes(listaEstudiantes);
        if (Array.isArray(res.data?.criterios)) {
          setCriteriosGrupoApi(res.data.criterios);
        } else {
          setCriteriosGrupoApi(null);
        }

        const initialEvaluaciones = {};
        listaEstudiantes.forEach((alumno) => {
          initialEvaluaciones[alumno.id_alumno] = {};
          (alumno.evaluaciones || []).forEach((ev) => {
            initialEvaluaciones[alumno.id_alumno][ev.id_criterio] = {
              indicador: ev.indicador,
              sugerencias: ev.sugerencias || '',
            };
          });
        });
        setEvaluaciones(initialEvaluaciones);
      } catch (err) {
        if (!mounted) return;
        console.error('Error al cargar estudiantes:', err);
        toast.error('No se pudo cargar la nómina de estudiantes.');
        setEstudiantes([]);
      } finally {
        if (mounted) setCargandoEstudiantes(false);
      }
    };

    cargarEstudiantes();
  }, [gradoSeleccionado, seccionSeleccionada, lapsoSeleccionado, enlaceConfig, tokenValue]);

  const handleCambiarIndicador = (idAlumno, idCriterio, nuevoIndicador) => {
    setEvaluaciones((prev) => {
      const alumnoEval = { ...prev[idAlumno] };
      alumnoEval[idCriterio] = {
        ...alumnoEval[idCriterio],
        indicador: nuevoIndicador,
      };
      return { ...prev, [idAlumno]: alumnoEval };
    });
  };

  const handleCambiarSugerencias = (idAlumno, idCriterio, valor) => {
    setEvaluaciones((prev) => {
      const alumnoEval = { ...prev[idAlumno] };
      alumnoEval[idCriterio] = {
        ...alumnoEval[idCriterio],
        sugerencias: valor,
      };
      return { ...prev, [idAlumno]: alumnoEval };
    });
  };

  const handleAplicarATodos = (idCriterio, indicador) => {
    setEvaluaciones((prev) => {
      const next = { ...prev };
      estudiantes.forEach((alumno) => {
        if (!next[alumno.id_alumno]) next[alumno.id_alumno] = {};
        next[alumno.id_alumno][idCriterio] = {
          ...next[alumno.id_alumno][idCriterio],
          indicador,
        };
      });
      return next;
    });
  };

  const handleGuardarCalificaciones = async () => {
    if (!gradoSeleccionado || !seccionSeleccionada) {
      toast.warning('Seleccione grado y sección.');
      return;
    }
    const lapso = lapsoSeleccionado || enlaceConfig.lapso_permitido;
    if (!lapso) {
      toast.warning('Seleccione un lapso.');
      return;
    }

    const alumnos_evaluaciones = estudiantes.map((alumno) => {
      const evalsAlumno = evaluaciones[alumno.id_alumno] || {};
      const evaluacionesList = Object.entries(evalsAlumno).map(
        ([idCriterio, datos]) => ({
          id_criterio: parseInt(idCriterio),
          indicador: datos.indicador || '',
          sugerencias: datos.sugerencias || '',
        })
      );
      return {
        alumno_id: alumno.id_alumno,
        evaluaciones: evaluacionesList.filter((e) => e.indicador),
      };
    });

    if (alumnos_evaluaciones.some((a) => a.evaluaciones.length === 0)) {
      toast.warning('Algunos estudiantes no tienen evaluaciones asignadas.');
      return;
    }

    try {
      setGuardando(true);
      const res = await guardarCalificacionesPublica({
        token: tokenValue,
        grado: String(gradoSeleccionado.id_grado),
        seccion: String(seccionSeleccionada.id_seccion),
        lapso: lapso,
        alumnos_evaluaciones,
      });
      setResultadoGuardado(res.data);
      setGuardadoExitoso(true);
      toast.success('¡Calificaciones guardadas con éxito!');
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err) {
      console.error('Error al guardar calificaciones:', err);
      const msg =
        err.response?.data?.detail ||
        'Error al guardar las calificaciones. Verifique su conexión y reintente.';
      toast.error(msg);
    } finally {
      setGuardando(false);
    }
  };

  const handleGuardarOtro = () => {
    setGuardadoExitoso(false);
    setResultadoGuardado(null);
    setEvaluaciones({});
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleCrearCriterio = async (e) => {
    e.preventDefault();
    const descripcion = nuevoCriterioDesc.trim();
    const materia = nuevoCriterioMateria.trim() || 'General';
    if (!descripcion) {
      toast.warning('Escriba la descripción del criterio cualitativo.');
      return;
    }
    const lapso = lapsoSeleccionado || enlaceConfig?.lapso_permitido;
    if (!gradoSeleccionado || !seccionSeleccionada || !lapso) {
      toast.warning('Seleccione grado, sección y lapso primero.');
      return;
    }
    try {
      setCreandoCriterio(true);
      const res = await crearCriterioPublico({
        token: tokenValue,
        grado: gradoSeleccionado.id_grado,
        seccion: seccionSeleccionada.id_seccion,
        lapso,
        materia_nombre: materia,
        descripcion_criterio: descripcion,
      });
      const nuevoCriterio = res.data;
      setCriteriosGrupoApi((prev) => {
        const base = Array.isArray(prev) ? prev : criteriosGrupo;
        if (base.some((c) => c.id === nuevoCriterio.id)) return base;
        return [...base, nuevoCriterio];
      });
      setNuevoCriterioDesc('');
      setNuevoCriterioMateria('');
      setMostrarFormCriterio(false);
      toast.success('Criterio agregado al grupo');
    } catch (err) {
      console.error('Error al crear criterio:', err);
      toast.error(err.response?.data?.detail || 'No se pudo agregar el criterio.');
    } finally {
      setCreandoCriterio(false);
    }
  };

  const estudiantesFiltrados = useMemo(() => {
    if (!filtroNombre.trim()) return estudiantes;
    const term = filtroNombre.toLowerCase();
    return estudiantes.filter(
      (a) =>
        (a.primer_nombre || '').toLowerCase().includes(term) ||
        (a.segundo_nombre || '').toLowerCase().includes(term) ||
        (a.primer_apellido || '').toLowerCase().includes(term) ||
        (a.segundo_apellido || '').toLowerCase().includes(term) ||
        (a.cedula_escolar || '').toLowerCase().includes(term)
    );
  }, [estudiantes, filtroNombre]);

  const criteriosGrupo = useMemo(() => {
    if (Array.isArray(criteriosGrupoApi)) return criteriosGrupoApi;
    if (!gradoSeleccionado || !seccionSeleccionada) return [];
    const grupo = criteriosPorGrado.find(
      (g) => g.id_grado === gradoSeleccionado.id_grado && g.id_seccion === seccionSeleccionada.id_seccion
    );
    return grupo ? grupo.criterios : [];
  }, [criteriosGrupoApi, gradoSeleccionado, seccionSeleccionada, criteriosPorGrado]);

  const metricas = useMemo(() => {
    const total = estudiantes.length * criteriosGrupo.length;
    let completadas = 0;
    const idsValidos = new Set(criteriosGrupo.map((c) => c.id));
    estudiantes.forEach((alumno) => {
      const evals = evaluaciones[alumno.id_alumno] || {};
      Object.entries(evals).forEach(([idCriterio, datos]) => {
        if (idsValidos.has(Number(idCriterio)) && datos?.indicador) completadas++;
      });
    });
    return { total, completadas };
  }, [estudiantes, criteriosGrupo, evaluaciones]);

  if (verificando) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 px-4">
        <div className="text-center p-8 bg-white rounded-2xl shadow-sm border border-slate-200 max-w-sm w-full">
          <Clock className="w-10 h-10 text-blue-600 mb-3 animate-spin mx-auto" />
          <h2 className="text-base font-semibold text-slate-800">Verificando enlace</h2>
          <p className="text-xs text-slate-500 mt-1">
            Validando acceso al registro de calificaciones públicas...
          </p>
        </div>
      </div>
    );
  }

  if (!enlaceConfig || !enlaceConfig.activo || errorValidacion) {
    const irAlLogin = () => {
      clearStoredAuth();
      navigate('/login', { replace: true });
    };
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 px-4 py-8">
        <div className="w-full max-w-md bg-white rounded-2xl shadow-lg border border-slate-100 p-8 text-center">
          <div className="w-16 h-16 rounded-full bg-rose-100 flex items-center justify-center mx-auto mb-6">
            <AlertCircle className="w-8 h-8 text-rose-600" />
          </div>
          <h1 className="text-2xl font-bold text-slate-800 mb-2">Enlace no disponible</h1>
          <p className="text-slate-600 mb-6">
            Este enlace ha vencido o no es válido. Comuníquese con la dirección del plantel para solicitar un nuevo enlace.
          </p>
          <button type="button" onClick={irAlLogin} className="inline-flex items-center gap-2 bg-blue-600 text-white font-medium py-3 px-6 rounded-xl hover:bg-blue-700 transition shadow-sm">
            <ArrowLeft className="w-4 h-4" /> Ir al inicio de sesión
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 antialiased pb-20">
      {/* Encabezado Principal */}
      <header className="bg-white border-b border-slate-200 sticky top-0 z-20 shadow-xs">
        <div className="max-w-4xl mx-auto px-4 py-3.5 sm:py-4 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-10 h-10 rounded-xl bg-indigo-600 text-white flex items-center justify-center shadow-sm shrink-0">
              <FileText className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600 bg-indigo-50 px-2 py-0.5 rounded-full border border-indigo-100">
                  Carga Pública de Calificaciones
                </span>
                <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse"></span>
                  Enlace Activo
                </span>
              </div>
              <h1 className="text-base sm:text-lg font-bold text-slate-900 truncate mt-0.5">
                {enlaceConfig.nombre_institucion || 'Registro de Calificaciones Públicas'}
              </h1>
            </div>
          </div>

          <div className="hidden sm:flex items-center gap-1.5 text-xs text-slate-600 bg-slate-100 px-3 py-1.5 rounded-lg border border-slate-200">
            {enlaceConfig.periodo_escolar && (
              <span className="flex items-center gap-1 capitalize truncate">
                {enlaceConfig.periodo_escolar}
              </span>
            )}
            {lapsoSeleccionado && (
              <span className="flex items-center gap-1 capitalize truncate">
                Lapso {lapsoSeleccionado}
              </span>
            )}
          </div>

          <div className="sm:hidden px-4 py-1.5 bg-slate-100 border-t border-slate-200 flex items-center justify-between text-xs text-slate-600">
            <span className="flex items-center gap-1.5 capitalize truncate">
              {enlaceConfig.periodo_escolar || ''}
            </span>
            {gradoSeleccionado && (
              <span className="font-semibold text-indigo-700 truncate ml-2">
                {gradoSeleccionado.nombre_grado} {seccionSeleccionada?.nombre_seccion}
              </span>
            )}
          </div>
        </div>
      </header>

      {/* Contenido Principal */}
      <main className="max-w-4xl mx-auto px-4 py-6">
        {/* Banner de Confirmación de Guardado */}
        {guardadoExitoso && (
          <div className="mb-6 p-4 sm:p-5 bg-emerald-50 border border-emerald-200 rounded-2xl shadow-xs">
            <div className="flex items-start gap-3">
              <div className="w-9 h-9 rounded-full bg-emerald-600 text-white flex items-center justify-center shrink-0">
                <Check className="w-5 h-5 stroke-[2.5]" />
              </div>
              <div className="flex-1 min-w-0">
                <h3 className="text-sm sm:text-base font-bold text-emerald-900">
                  ¡Calificaciones Guardadas Correctamente!
                </h3>
                <p className="text-xs sm:text-sm text-emerald-700 mt-0.5">
                  Los registros de calificación para{' '}
                  <strong>
                    {gradoSeleccionado?.nombre_grado} - Sección {seccionSeleccionada?.nombre_seccion}
                  </strong>{' '}
                  han sido guardados en el sistema escolar.
                </p>
                {resultadoGuardado && (
                  <div className="mt-3 flex flex-wrap gap-2 text-xs">
                    <span className="bg-emerald-100 text-emerald-800 px-2.5 py-1 rounded-md font-medium">
                      Creadas: {resultadoGuardado.creadas ?? 0}
                    </span>
                    <span className="bg-emerald-100 text-emerald-800 px-2.5 py-1 rounded-md font-medium">
                      Actualizadas: {resultadoGuardado.actualizadas ?? 0}
                    </span>
                  </div>
                )}
              </div>
            </div>
            <div className="mt-4 flex justify-end">
              <button
                onClick={handleGuardarOtro}
                className="flex items-center gap-2 bg-indigo-600 text-white px-4 py-2 rounded-lg hover:bg-indigo-700 transition-colors text-sm font-medium"
              >
                <RotateCcw className="w-4 h-4" /> Guardar otra sección
              </button>
            </div>
          </div>
        )}

        {/* Paso 1: Selección de Contexto (Grado, Sección, Lapso) */}
        <section className="mb-6">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <span className="w-6 h-6 rounded-full bg-indigo-600 text-white flex items-center justify-center text-xs font-bold">
                1
              </span>
              <h2 className="text-sm sm:text-base font-bold text-slate-900">
                Seleccione Grado, Sección y Lapso
              </h2>
            </div>
            {gradoSeleccionado && (
              <button
                onClick={() => setGradoSeleccionado(null)}
                className="text-xs text-indigo-600 hover:text-indigo-800 font-medium inline-flex items-center gap-1"
              >
                <RotateCcw className="w-3 h-3" /> Cambiar grupo
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3">
            {/* Grado */}
            <div className="space-y-2">
              <label className="text-xs font-medium text-slate-700">
                Grado
              </label>
              <select
                value={gradoSeleccionado?.id_grado || ''}
                onChange={(e) => {
                  const id = e.target.value;
                  const g = gradosDisponibles.find((gd) => gd.id_grado == id);
                  setGradoSeleccionado(g || null);
                  setSeccionSeleccionada(null);
                }}
                className="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none bg-white"
              >
                <option value="">Seleccionar grado...</option>
                {gradosDisponibles.map((g) => (
                  <option key={g.id_grado} value={g.id_grado}>
                    {g.nombre_grado}
                  </option>
                ))}
              </select>
            </div>

            {/* Sección */}
            <div className="space-y-2">
              <label className="text-xs font-medium text-slate-700">
                Sección
              </label>
              <select
                value={seccionSeleccionada?.id_seccion || ''}
                disabled={!gradoSeleccionado}
                onChange={(e) => {
                  const id = e.target.value;
                  const s = gradosDisponibles.find(
                    (g) => g.id_grado === gradoSeleccionado?.id_grado && g.id_seccion == id
                  );
                  setSeccionSeleccionada(s || null);
                }}
                className={`w-full border rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none bg-white ${
                  !gradoSeleccionado ? 'bg-slate-100 text-slate-400 cursor-not-allowed' : ''
                }`}
              >
                <option value="">Seleccionar sección...</option>
                {gradoSeleccionado &&
                  gradosDisponibles
                    .filter((g) => g.id_grado === gradoSeleccionado.id_grado)
                    .map((g) => (
                      <option key={g.id_seccion} value={g.id_seccion}>
                        {g.nombre_seccion}
                      </option>
                    ))}
              </select>
            </div>

            {/* Lapso */}
            <div className="space-y-2">
              <label className="text-xs font-medium text-slate-700">
                Lapso / Momento
              </label>
              <select
                value={lapsoSeleccionado || ''}
                onChange={(e) =>
                  setLapsoSeleccionado(e.target.value ? parseInt(e.target.value) : null)
                }
                className="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none bg-white"
              >
                <option value="">Seleccionar lapso...</option>
                {[1, 2, 3].map((n) => (
                  <option key={n} value={n}>
                    {n}er Lapso
                  </option>
                ))}
              </select>
              {enlaceConfig.lapso_permitido && (
                <p className="text-[10px] text-indigo-600 font-medium mt-0.5">
                  Este enlace está restringido al lapso {enlaceConfig.lapso_permitido}
                </p>
              )}
            </div>

            <div className="flex items-end">
              <button
                className="flex items-center justify-center gap-2 bg-indigo-600 text-white px-4 py-2.5 rounded-lg hover:bg-indigo-700 disabled:opacity-50 text-sm font-medium transition shadow-sm"
                disabled={!gradoSeleccionado || !seccionSeleccionada || !lapsoSeleccionado}
              >
                <Users className="w-4 h-4" /> Cargar Nómina
              </button>
            </div>
          </div>
        </section>

        {/* Paso 2: Listado de Estudiantes y Carga de Notas */}
        {(gradoSeleccionado && seccionSeleccionada && lapsoSeleccionado) && (
          <section className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
            <div className="p-4 sm:p-5 bg-gradient-to-r from-indigo-900 to-indigo-800 text-white">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <div className="text-xs uppercase font-semibold text-indigo-300 tracking-wider">
                    Paso 2 • Registro de Calificaciones
                  </div>
                  <h3 className="text-lg sm:text-xl font-bold mt-0.5">
                    {gradoSeleccionado.nombre_grado} — Sección {seccionSeleccionada.nombre_seccion}
                  </h3>
                  <p className="text-xs text-indigo-200 mt-0.5">
                    Lapso {lapsoSeleccionado} • {estudiantes.length} estudiantes inscritos
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-2 sm:pt-0 border-t border-indigo-700 sm:border-0">
                  <button
                    type="button"
                    onClick={() => setMostrarFormCriterio((prev) => !prev)}
                    className="inline-flex items-center gap-1.5 bg-white text-indigo-800 hover:bg-indigo-50 text-xs font-semibold px-3.5 py-2 rounded-lg transition shadow-xs"
                  >
                    {mostrarFormCriterio ? <X className="w-3.5 h-3.5" /> : <Plus className="w-3.5 h-3.5" />}
                    {mostrarFormCriterio ? 'Cerrar' : '+ Agregar Criterio'}
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2 mt-4 pt-3 border-t border-indigo-700 text-center text-xs">
                <div className="bg-indigo-800/80 rounded-lg p-2 border border-indigo-700">
                  <span className="text-emerald-400 font-bold text-sm block">
                    {metricas.completadas}
                  </span>
                  <span className="text-slate-400 text-[11px]">Evaluaciones</span>
                </div>
                <div className="bg-indigo-800/80 rounded-lg p-2 border border-indigo-700">
                  <span className="text-indigo-400 font-bold text-sm block">
                    {metricas.total - metricas.completadas}
                  </span>
                  <span className="text-slate-400 text-[11px]">Pendientes</span>
                </div>
                <div className="bg-indigo-800/80 rounded-lg p-2 border border-indigo-700">
                  <span className="text-slate-300 font-bold text-sm block">
                    {metricas.total}
                  </span>
                  <span className="text-slate-400 text-[11px]">Total</span>
                </div>
              </div>
            </div>

            {mostrarFormCriterio && (
              <form
                onSubmit={handleCrearCriterio}
                className="p-4 sm:p-5 bg-indigo-50/70 border-b border-indigo-200 space-y-3"
              >
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-bold text-indigo-950">
                    Nuevo Criterio Cualitativo (aplica a todo el grupo)
                  </h4>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">
                      Área / Materia (opcional)
                    </label>
                    <input
                      type="text"
                      value={nuevoCriterioMateria}
                      onChange={(e) => setNuevoCriterioMateria(e.target.value)}
                      placeholder="Ej: Matemática, Lengua..."
                      maxLength={100}
                      className="w-full text-xs sm:text-sm bg-white border border-slate-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-xs font-medium text-slate-700 mb-1">
                      Descripción del Criterio / Indicador *
                    </label>
                    <input
                      type="text"
                      value={nuevoCriterioDesc}
                      onChange={(e) => setNuevoCriterioDesc(e.target.value)}
                      placeholder="Ej: Identifica y resuelve operaciones básicas de fracciones"
                      maxLength={255}
                      required
                      className="w-full text-xs sm:text-sm bg-white border border-slate-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    />
                  </div>
                </div>
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setMostrarFormCriterio(false)}
                    className="px-3 py-1.5 text-xs font-medium text-slate-600 bg-white border border-slate-300 rounded-lg hover:bg-slate-50"
                  >
                    Cancelar
                  </button>
                  <button
                    type="submit"
                    disabled={creandoCriterio || !nuevoCriterioDesc.trim()}
                    className="inline-flex items-center gap-1.5 px-4 py-1.5 text-xs font-semibold text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 disabled:opacity-50"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    {creandoCriterio ? 'Guardando...' : 'Guardar Criterio'}
                  </button>
                </div>
              </form>
            )}

            <div className="p-3.5 sm:p-4 bg-slate-50 border-b border-slate-200">
              <div className="flex items-center gap-2">
                <Search className="w-4 h-4 text-slate-400 shrink-0" />
                <input
                  type="text"
                  placeholder="Buscar estudiante por nombre o cédula..."
                  value={filtroNombre}
                  onChange={(e) => setFiltroNombre(e.target.value)}
                  className="flex-1 text-xs sm:text-sm bg-white border border-slate-300 rounded-xl px-3.5 py-2.5 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 shadow-2xs"
                />
              </div>
            </div>

            <div className="p-3.5 sm:p-5">
              {cargandoEstudiantes ? (
                <div className="py-12 text-center">
                  <Clock className="w-8 h-8 text-indigo-600 animate-spin mx-auto mb-2" />
                  <p className="text-xs sm:text-sm text-slate-500">
                    Cargando nómina de estudiantes...
                  </p>
                </div>
              ) : estudiantes.length === 0 ? (
                <div className="py-12 text-center text-slate-500 text-xs sm:text-sm">
                  <Users className="w-10 h-10 text-slate-300 mx-auto mb-2" />
                  No hay estudiantes activos registrados en este grupo y lapso.
                </div>
              ) : criteriosGrupo.length === 0 ? (
                <div className="py-10 px-4 text-center bg-slate-50 rounded-xl border border-dashed border-slate-300">
                  <FileText className="w-10 h-10 text-indigo-400 mx-auto mb-2" />
                  <h4 className="text-sm font-bold text-slate-800">
                    Aún no hay criterios cualitativos para este grupo y lapso
                  </h4>
                  <p className="text-xs text-slate-500 mt-1 max-w-md mx-auto">
                    Se cargaron {estudiantes.length} estudiantes. Agrega uno o más criterios cualitativos para comenzar a evaluar a toda la sección.
                  </p>
                  <button
                    type="button"
                    onClick={() => setMostrarFormCriterio(true)}
                    className="mt-4 inline-flex items-center gap-1.5 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-4 py-2.5 rounded-lg transition shadow-xs"
                  >
                    <Plus className="w-4 h-4" /> + Agregar Criterio
                  </button>
                </div>
              ) : estudiantesFiltrados.length === 0 ? (
                <div className="py-8 text-center text-slate-500 text-xs sm:text-sm">
                  No se encontraron estudiantes con el criterio de búsqueda "{filtroNombre}".
                </div>
              ) : (
                <div className="space-y-2.5">
                  {estudiantesFiltrados.map((alumno, idx) => {
                    const alumnoEval = evaluaciones[alumno.id_alumno] || {};
                    return (
                      <div
                        key={alumno.id_alumno}
                        className="p-3 sm:p-3.5 rounded-xl border transition-colors flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-white"
                      >
                        <div className="flex items-center gap-3 min-w-0 mb-2 sm:mb-0">
                          <span className="w-6 text-center text-xs font-semibold text-slate-400 shrink-0">
                            {idx + 1}
                          </span>
                          <div className="min-w-0">
                            <div className="text-sm font-bold text-slate-900 truncate">
                              {alumno.primer_nombre} {alumno.segundo_nombre} {alumno.primer_apellido} {alumno.segundo_apellido}
                            </div>
                            <div className="text-xs text-slate-500 truncate mt-0.5">
                              Céd. Escolar: {alumno.cedula_escolar || 'Sin registrar'}
                            </div>
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center gap-2 self-end sm:self-center shrink-0 w-full sm:w-auto">
                          {criteriosGrupo.map((criterio) => {
                            const ev = alumnoEval[criterio.id];
                            const indicadorActual = ev?.indicador || '';
                            return (
                              <div
                                key={criterio.id}
                                className="flex flex-col items-start gap-1.5 px-2.5 py-2 rounded-lg border border-slate-200 bg-slate-50/70 text-xs max-w-xs"
                                title={criterio.descripcion_criterio}
                              >
                                <span className="text-[10px] font-semibold text-indigo-700 uppercase tracking-wide leading-none">
                                  {criterio.materia_nombre || 'General'}
                                </span>
                                <span className="text-[11px] font-medium text-slate-700 leading-snug line-clamp-2">
                                  {criterio.descripcion_criterio}
                                </span>
                                <div className="flex gap-1">
                                  {INDICADORES_VALIDOS.map((ind) => (
                                    <button
                                      key={ind}
                                      type="button"
                                      onClick={() =>
                                        handleCambiarIndicador(
                                          alumno.id_alumno,
                                          criterio.id,
                                          ind
                                        )
                                      }
                                      className={`w-5 h-5 rounded text-[10px] font-bold transition-all ${
                                        indicadorActual === ind
                                          ? `${INDICADOR_COLORS[ind]} shadow-xs`
                                          : 'bg-white text-slate-400 border border-slate-200 hover:bg-slate-50 hover:text-indigo-700'
                                      }`}
                                    >
                                      {ind}
                                    </button>
                                  ))}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {estudiantes.length > 0 && (
              <div className="p-4 sm:p-5 bg-slate-50 border-t border-slate-200 flex flex-col sm:flex-row items-center justify-between gap-3 sticky bottom-0 z-10">
                <div className="text-xs text-slate-500 text-center sm:text-left">
                  <span>
                    Total a registrar: <strong>{estudiantes.length} estudiantes</strong> x{' '}
                    {criteriosGrupo.length} criterios ={' '}
                    <strong>{estudiantes.length * criteriosGrupo.length}</strong> evaluaciones
                  </span>
                  <span className="ml-4 text-emerald-600 font-medium">
                    {metricas.completadas} / {metricas.total} completadas
                  </span>
                </div>

                <button
                  type="button"
                  onClick={handleGuardarCalificaciones}
                  disabled={
                    guardando ||
                    metricas.completadas === 0 ||
                    estudiantes.length === 0
                  }
                  className="w-full sm:w-auto inline-flex items-center justify-center gap-2 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-semibold px-6 py-3 rounded-xl transition shadow-md shadow-indigo-500/20"
                >
                  {guardando ? (
                    <>
                      <Clock className="w-4 h-4 animate-spin" /> Guardando Calificaciones...
                    </>
                  ) : (
                    <>
                      <Save className="w-4 h-4" /> Guardar Calificaciones
                    </>
                  )}
                </button>
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
