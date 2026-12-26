import { useEffect, useState } from 'react';
import { toast } from 'react-toastify';
import {
  Building2,
  CheckCircle2,
  Edit3,
  PauseCircle,
  Plus,
  ShieldCheck,
  Trash2,
  Users,
  X,
} from 'lucide-react';
import {
  actualizarInstitucion,
  crearInstitucionConAdmin,
  eliminarInstitucion,
  listarInstituciones,
} from '../api/saas';

const INITIAL_CREATE_FORM = {
  nombre: '',
  codigo_dea: '',
  codigo_plantel: '',
  municipio: '',
  parroquia: '',
  cdce_estadal: '',
  director_nombre: '',
  telefono: '',
  plan: 'ESTANDAR',
  admin_nombre_usuario: '',
  admin_email: '',
  admin_password: '',
  niveles: ['Preescolar', 'Primaria', 'Media General'],
  secciones: ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'],
  periodo_inicial: '2026-2027',
};

const INITIAL_EDIT_FORM = {
  nombre: '',
  codigo_dea: '',
  codigo_plantel: '',
  municipio: '',
  parroquia: '',
  cdce_estadal: '',
  director_nombre: '',
  telefono: '',
  plan: 'ESTANDAR',
};

const PLAN_OPTIONS = [
  { value: 'ESTANDAR', label: 'Estándar' },
  { value: 'PRO', label: 'Pro' },
  { value: 'ENTERPRISE', label: 'Enterprise' },
];

export default function InstitucionesSaaS() {
  const [instituciones, setInstituciones] = useState([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const [createOpen, setCreateOpen] = useState(false);
  const [createForm, setCreateForm] = useState(INITIAL_CREATE_FORM);
  const [seccionesExtras, setSeccionesExtras] = useState('');

  const [editingInst, setEditingInst] = useState(null);
  const [editForm, setEditForm] = useState(INITIAL_EDIT_FORM);
  const [deletingInst, setDeletingInst] = useState(null);
  const [deleteConfirmation, setDeleteConfirmation] = useState('');

  const cargarInstituciones = async () => {
    setLoading(true);
    try {
      const { data } = await listarInstituciones();
      setInstituciones(Array.isArray(data) ? data : data?.results || []);
    } catch {
      toast.error('No se pudieron cargar las instituciones SaaS.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    cargarInstituciones();
  }, []);

  const totalColegios = instituciones.length;
  const colegiosActivos = instituciones.filter((item) => item.activo).length;
  const colegiosSuspendidos = totalColegios - colegiosActivos;
  const totalAlumnosPlataforma = instituciones.reduce(
    (acc, item) => acc + (Number(item.total_alumnos) || 0),
    0,
  );

  const handleToggleActivo = async (inst) => {
    const nuevoEstado = !inst.activo;
    const accion = nuevoEstado ? 'reactivar' : 'suspender';
    const confirmado = window.confirm(
      `¿Confirmas que deseas ${accion} el acceso para "${inst.nombre}"?`,
    );
    if (!confirmado) {
      return;
    }

    try {
      const { data } = await actualizarInstitucion(inst.id_institucion, {
        activo: nuevoEstado,
      });
      setInstituciones((prev) =>
        prev.map((item) =>
          item.id_institucion === inst.id_institucion ? { ...item, ...data } : item,
        ),
      );
      toast.success(
        nuevoEstado
          ? `Institución "${inst.nombre}" reactivada.`
          : `Institución "${inst.nombre}" suspendida.`,
      );
    } catch {
      toast.error('No se pudo actualizar el estado de la institución.');
    }
  };

  const handleOpenEdit = (inst) => {
    setEditingInst(inst);
    setEditForm({
      nombre: inst.nombre || '',
      codigo_dea: inst.codigo_dea || '',
      codigo_plantel: inst.codigo_plantel || '',
      municipio: inst.municipio || '',
      parroquia: inst.parroquia || '',
      cdce_estadal: inst.cdce_estadal || '',
      director_nombre: inst.director_nombre || '',
      telefono: inst.telefono || '',
      plan: inst.plan || 'ESTANDAR',
    });
  };

  const handleCreateSubmit = async (e) => {
    e.preventDefault();
    if (!createForm.nombre.trim()) {
      toast.error('El nombre de la institución es obligatorio.');
      return;
    }

    setSubmitting(true);
    try {
      const seccionesExtraParseadas = seccionesExtras
        .split(',')
        .map((seccion) => seccion.trim().toUpper())
        .filter(Boolean);
      await crearInstitucionConAdmin({
        ...createForm,
        secciones: [...new Set([...createForm.secciones, ...seccionesExtraParseadas])],
      });
      toast.success('Escuela y administrador inicial registrados correctamente.');
      setCreateOpen(false);
      setCreateForm(INITIAL_CREATE_FORM);
      setSeccionesExtras('');
      await cargarInstituciones();
    } catch (error) {
      const detail = error.response?.data;
      const mensaje =
        typeof detail === 'object' && detail !== null
          ? Object.values(detail).flat().join(' ')
          : 'No se pudo registrar la institución.';
      toast.error(mensaje);
    } finally {
      setSubmitting(false);
    }
  };

  const handleEditSubmit = async (e) => {
    e.preventDefault();
    if (!editingInst || !editForm.nombre.trim()) {
      toast.error('El nombre de la institución es obligatorio.');
      return;
    }

    setSubmitting(true);
    try {
      const { data } = await actualizarInstitucion(editingInst.id_institucion, editForm);
      setInstituciones((prev) =>
        prev.map((item) =>
          item.id_institucion === editingInst.id_institucion ? { ...item, ...data } : item,
        ),
      );
      toast.success('Datos del plantel actualizados.');
      setEditingInst(null);
    } catch {
      toast.error('No se pudieron guardar los cambios del plantel.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async () => {
    if (!deletingInst || deleteConfirmation !== deletingInst.nombre) {
      toast.error('Escribe el nombre exacto de la escuela para confirmar.');
      return;
    }

    setSubmitting(true);
    try {
      await eliminarInstitucion(deletingInst.id_institucion);
      setInstituciones((prev) =>
        prev.filter((item) => item.id_institucion !== deletingInst.id_institucion),
      );
      toast.success(`Institución "${deletingInst.nombre}" eliminada correctamente.`);
      setDeletingInst(null);
      setDeleteConfirmation('');
    } catch {
      toast.error('No se pudo eliminar la institución.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Encabezado */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[#0F172A]">Instituciones SaaS</h1>
          <p className="text-sm text-slate-500">
            Gestión multi-tenant de colegios, suscripciones y métricas globales.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setCreateOpen(true)}
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-semibold text-white rounded-lg bg-[#0284C7] hover:bg-sky-700 transition-colors shadow-sm"
        >
          <Plus className="w-4 h-4" />
          Registrar Nueva Escuela
        </button>
      </div>

      {/* 4 Tarjetas métricas */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="p-5 bg-white border border-slate-200 rounded-xl shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-500">Total Colegios</span>
            <Building2 className="w-5 h-5 text-[#0284C7]" />
          </div>
          <p className="mt-2 text-3xl font-bold text-[#0F172A]">{totalColegios}</p>
        </div>

        <div className="p-5 bg-white border border-slate-200 rounded-xl shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-500">Colegios Activos</span>
            <CheckCircle2 className="w-5 h-5 text-[#10B981]" />
          </div>
          <p className="mt-2 text-3xl font-bold text-[#10B981]">{colegiosActivos}</p>
        </div>

        <div className="p-5 bg-white border border-slate-200 rounded-xl shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-500">Suspendidos</span>
            <PauseCircle className="w-5 h-5 text-rose-500" />
          </div>
          <p className="mt-2 text-3xl font-bold text-rose-600">{colegiosSuspendidos}</p>
        </div>

        <div className="p-5 bg-white border border-slate-200 rounded-xl shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-500">
              Total Alumnos en Plataforma
            </span>
            <Users className="w-5 h-5 text-[#0284C7]" />
          </div>
          <p className="mt-2 text-3xl font-bold text-[#0F172A]">{totalAlumnosPlataforma}</p>
        </div>
      </div>

      {/* Tabla responsive */}
      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200">
            <thead className="bg-slate-50">
              <tr>
                <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Nombre
                </th>
                <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Código DEA
                </th>
                <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Municipio
                </th>
                <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Plan
                </th>
                <th className="px-4 py-3 text-center text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Alumnos
                </th>
                <th className="px-4 py-3 text-center text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Personal
                </th>
                <th className="px-4 py-3 text-center text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Estado
                </th>
                <th className="px-4 py-3 text-right text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Acciones
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-sm text-slate-500">
                    Cargando instituciones...
                  </td>
                </tr>
              ) : instituciones.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-sm text-slate-500">
                    No hay instituciones registradas.
                  </td>
                </tr>
              ) : (
                instituciones.map((inst) => (
                  <tr key={inst.id_institucion} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-sm text-[#0F172A]">{inst.nombre}</div>
                      {inst.director_nombre && (
                        <div className="text-xs text-slate-500">Dir. {inst.director_nombre}</div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-sm text-slate-600">
                      {inst.codigo_dea || '—'}
                    </td>
                    <td className="px-4 py-3 text-sm text-slate-600">
                      {inst.municipio || '—'}
                    </td>
                    <td className="px-4 py-3 text-sm">
                      <span className="inline-flex px-2.5 py-0.5 text-xs font-semibold rounded-full bg-sky-50 text-[#0284C7] border border-sky-200">
                        {inst.plan || 'ESTANDAR'}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-sm text-center font-medium text-[#0F172A]">
                      {inst.total_alumnos ?? 0}
                    </td>
                    <td className="px-4 py-3 text-sm text-center font-medium text-[#0F172A]">
                      {inst.total_personal ?? 0}
                    </td>
                    <td className="px-4 py-3 text-center">
                      <span
                        className={`inline-flex px-2.5 py-0.5 text-xs font-semibold rounded-full ${
                          inst.activo
                            ? 'bg-emerald-50 text-[#10B981] border border-emerald-200'
                            : 'bg-rose-50 text-rose-700 border border-rose-200'
                        }`}
                      >
                        {inst.activo ? 'Activo' : 'Suspendido'}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => handleToggleActivo(inst)}
                          role="switch"
                          aria-checked={inst.activo}
                          aria-label={
                            inst.activo
                              ? `Suspender ${inst.nombre}`
                              : `Reactivar ${inst.nombre}`
                          }
                          title={inst.activo ? 'Suspender acceso' : 'Reactivar acceso'}
                          className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${
                            inst.activo ? 'bg-[#10B981]' : 'bg-slate-300'
                          }`}
                        >
                          <span
                            className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${
                              inst.activo ? 'translate-x-6' : 'translate-x-1'
                            }`}
                          />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleOpenEdit(inst)}
                          className="p-1.5 text-slate-500 hover:text-[#0284C7] hover:bg-sky-50 rounded-md transition-colors"
                          title="Editar datos del plantel"
                          aria-label={`Editar ${inst.nombre}`}
                        >
                          <Edit3 className="w-4 h-4" />
                        </button>
                        {inst.id_institucion !== 1 && (
                          <button
                            type="button"
                            onClick={() => {
                              setDeletingInst(inst);
                              setDeleteConfirmation('');
                            }}
                            className="p-1.5 text-red-500 hover:text-red-700 hover:bg-red-50 rounded-md transition-colors"
                            title="Eliminar institución"
                            aria-label={`Eliminar ${inst.nombre}`}
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Modal Registrar Nueva Escuela */}
      {createOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm">
          <div className="w-full max-w-2xl max-h-[90vh] overflow-y-auto bg-white rounded-xl shadow-xl border border-slate-200">
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200">
              <div className="flex items-center gap-2">
                <Building2 className="w-5 h-5 text-[#0284C7]" />
                <h2 className="text-lg font-bold text-[#0F172A]">Registrar Nueva Escuela</h2>
              </div>
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-600 rounded-md"
                aria-label="Cerrar modal"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleCreateSubmit} className="p-6 space-y-6">
              {/* Sección 1: Datos del Plantel */}
              <div className="space-y-4">
                <h3 className="text-sm font-semibold uppercase tracking-wider text-[#0284C7] border-b border-slate-100 pb-2">
                  1. Datos del Plantel
                </h3>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div className="sm:col-span-2">
                    <label className="block text-sm font-medium text-[#0F172A] mb-1">
                      Nombre de la institución *
                    </label>
                    <input
                      type="text"
                      required
                      value={createForm.nombre}
                      onChange={(e) =>
                        setCreateForm((prev) => ({ ...prev, nombre: e.target.value }))
                      }
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                      placeholder="Ej. U.E. Colegio San José"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-[#0F172A] mb-1">
                      Código DEA
                    </label>
                    <input
                      type="text"
                      value={createForm.codigo_dea}
                      onChange={(e) =>
                        setCreateForm((prev) => ({ ...prev, codigo_dea: e.target.value }))
                      }
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-[#0F172A] mb-1">
                      Código Plantel
                    </label>
                    <input
                      type="text"
                      value={createForm.codigo_plantel}
                      onChange={(e) =>
                        setCreateForm((prev) => ({ ...prev, codigo_plantel: e.target.value }))
                      }
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-[#0F172A] mb-1">
                      Municipio
                    </label>
                    <input
                      type="text"
                      value={createForm.municipio}
                      onChange={(e) =>
                        setCreateForm((prev) => ({ ...prev, municipio: e.target.value }))
                      }
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-[#0F172A] mb-1">
                      Parroquia
                    </label>
                    <input
                      type="text"
                      value={createForm.parroquia}
                      onChange={(e) =>
                        setCreateForm((prev) => ({ ...prev, parroquia: e.target.value }))
                      }
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-[#0F172A] mb-1">
                      CDCE Estadal
                    </label>
                    <input
                      type="text"
                      value={createForm.cdce_estadal}
                      onChange={(e) =>
                        setCreateForm((prev) => ({ ...prev, cdce_estadal: e.target.value }))
                      }
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-[#0F172A] mb-1">
                      Director(a)
                    </label>
                    <input
                      type="text"
                      value={createForm.director_nombre}
                      onChange={(e) =>
                        setCreateForm((prev) => ({ ...prev, director_nombre: e.target.value }))
                      }
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-[#0F172A] mb-1">
                      Teléfono
                    </label>
                    <input
                      type="text"
                      value={createForm.telefono}
                      onChange={(e) =>
                        setCreateForm((prev) => ({ ...prev, telefono: e.target.value }))
                      }
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-[#0F172A] mb-1">
                      Plan SaaS
                    </label>
                    <select
                      value={createForm.plan}
                      onChange={(e) =>
                        setCreateForm((prev) => ({ ...prev, plan: e.target.value }))
                      }
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                    >
                      {PLAN_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              </div>

              {/* Sección 2: Primer Administrador del Plantel */}
              <div className="space-y-4">
                <h3 className="flex items-center gap-1.5 text-sm font-semibold uppercase tracking-wider text-[#10B981] border-b border-slate-100 pb-2">
                  <ShieldCheck className="w-4 h-4" />
                  2. Primer Administrador del Plantel
                </h3>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                  <div>
                    <label className="block text-sm font-medium text-[#0F172A] mb-1">
                      Usuario de acceso *
                    </label>
                    <input
                      type="text"
                      required
                      value={createForm.admin_nombre_usuario}
                      onChange={(e) =>
                        setCreateForm((prev) => ({
                          ...prev,
                          admin_nombre_usuario: e.target.value,
                        }))
                      }
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#10B981]"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-[#0F172A] mb-1">
                      Correo *
                    </label>
                    <input
                      type="email"
                      required
                      value={createForm.admin_email}
                      onChange={(e) =>
                        setCreateForm((prev) => ({ ...prev, admin_email: e.target.value }))
                      }
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#10B981]"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-[#0F172A] mb-1">
                      Contraseña inicial *
                    </label>
                    <input
                      type="password"
                      required
                      value={createForm.admin_password}
                      onChange={(e) =>
                        setCreateForm((prev) => ({ ...prev, admin_password: e.target.value }))
                      }
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#10B981]"
                    />
                  </div>
                </div>
              </div>

              {/* Sección 3: Estructura Académica Inicial */}
              <div className="space-y-4">
                <h3 className="text-sm font-semibold uppercase tracking-wider text-violet-600 border-b border-slate-100 pb-2">
                  3. Estructura Académica Inicial
                </h3>
                <div>
                  <p className="mb-2 text-sm font-medium text-[#0F172A]">Niveles incluidos</p>
                  <div className="grid gap-2 sm:grid-cols-3">
                    {[
                      ['Preescolar', 'Inicial 1–3'],
                      ['Primaria', '1ro–6to Grado'],
                      ['Media General', '7mo a 2do Diversificado'],
                    ].map(([nivel, descripcion]) => (
                      <label key={nivel} className="flex items-start gap-2 p-3 border border-slate-200 rounded-lg cursor-pointer">
                        <input
                          type="checkbox"
                          checked={createForm.niveles.includes(nivel)}
                          onChange={(e) =>
                            setCreateForm((prev) => ({
                              ...prev,
                              niveles: e.target.checked
                                ? [...prev.niveles, nivel]
                                : prev.niveles.filter((item) => item !== nivel),
                            }))
                          }
                          className="mt-0.5"
                        />
                        <span>
                          <span className="block text-sm font-medium text-[#0F172A]">{nivel}</span>
                          <span className="block text-xs text-slate-500">{descripcion}</span>
                        </span>
                      </label>
                    ))}
                  </div>
                </div>
                <div>
                  <p className="mb-2 text-sm font-medium text-[#0F172A]">Secciones</p>
                  <div className="flex flex-wrap gap-2">
                    {['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'].map((seccion) => {
                      const seleccionada = createForm.secciones.includes(seccion);
                      return (
                        <button
                          key={seccion}
                          type="button"
                          onClick={() =>
                            setCreateForm((prev) => ({
                              ...prev,
                              secciones: seleccionada
                                ? prev.secciones.filter((item) => item !== seccion)
                                : [...prev.secciones, seccion],
                            }))
                          }
                          className={`w-10 h-10 text-sm font-semibold rounded-lg border ${
                            seleccionada
                              ? 'text-white bg-violet-600 border-violet-600'
                              : 'text-slate-600 bg-white border-slate-300'
                          }`}
                        >
                          {seccion}
                        </button>
                      );
                    })}
                  </div>
                  <label className="block mt-3 text-sm font-medium text-[#0F172A]">
                    Secciones adicionales (separadas por coma)
                    <input
                      type="text"
                      value={seccionesExtras}
                      onChange={(e) => setSeccionesExtras(e.target.value)}
                      className="mt-1 w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
                      placeholder="Ej. I, J"
                    />
                  </label>
                </div>
                <div>
                  <label className="block text-sm font-medium text-[#0F172A]">
                    Período Escolar Inicial
                    <input
                      type="text"
                      value={createForm.periodo_inicial}
                      onChange={(e) =>
                        setCreateForm((prev) => ({ ...prev, periodo_inicial: e.target.value }))
                      }
                      className="mt-1 w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
                      placeholder="2026-2027"
                    />
                  </label>
                </div>
              </div>

              <div className="flex justify-end gap-3 pt-4 border-t border-slate-200">
                <button
                  type="button"
                  onClick={() => setCreateOpen(false)}
                  className="px-4 py-2 text-sm font-medium text-slate-600 bg-slate-100 hover:bg-slate-200 rounded-lg"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-4 py-2 text-sm font-semibold text-white bg-[#0284C7] hover:bg-sky-700 disabled:opacity-60 rounded-lg"
                >
                  {submitting ? 'Registrando...' : 'Registrar Escuela'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal Editar Plantel */}
      {editingInst && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm">
          <div className="w-full max-w-xl max-h-[90vh] overflow-y-auto bg-white rounded-xl shadow-xl border border-slate-200">
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200">
              <h2 className="text-lg font-bold text-[#0F172A]">Editar Datos del Plantel</h2>
              <button
                type="button"
                onClick={() => setEditingInst(null)}
                className="p-1 text-slate-400 hover:text-slate-600 rounded-md"
                aria-label="Cerrar edición"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleEditSubmit} className="p-6 space-y-4">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <label className="block text-sm font-medium text-[#0F172A] mb-1">
                    Nombre de la institución *
                  </label>
                  <input
                    type="text"
                    required
                    value={editForm.nombre}
                    onChange={(e) =>
                      setEditForm((prev) => ({ ...prev, nombre: e.target.value }))
                    }
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-[#0F172A] mb-1">
                    Código DEA
                  </label>
                  <input
                    type="text"
                    value={editForm.codigo_dea}
                    onChange={(e) =>
                      setEditForm((prev) => ({ ...prev, codigo_dea: e.target.value }))
                    }
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-[#0F172A] mb-1">
                    Código Plantel
                  </label>
                  <input
                    type="text"
                    value={editForm.codigo_plantel}
                    onChange={(e) =>
                      setEditForm((prev) => ({ ...prev, codigo_plantel: e.target.value }))
                    }
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-[#0F172A] mb-1">
                    Municipio
                  </label>
                  <input
                    type="text"
                    value={editForm.municipio}
                    onChange={(e) =>
                      setEditForm((prev) => ({ ...prev, municipio: e.target.value }))
                    }
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-[#0F172A] mb-1">
                    Parroquia
                  </label>
                  <input
                    type="text"
                    value={editForm.parroquia}
                    onChange={(e) =>
                      setEditForm((prev) => ({ ...prev, parroquia: e.target.value }))
                    }
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-[#0F172A] mb-1">
                    CDCE Estadal
                  </label>
                  <input
                    type="text"
                    value={editForm.cdce_estadal}
                    onChange={(e) =>
                      setEditForm((prev) => ({ ...prev, cdce_estadal: e.target.value }))
                    }
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-[#0F172A] mb-1">
                    Director(a)
                  </label>
                  <input
                    type="text"
                    value={editForm.director_nombre}
                    onChange={(e) =>
                      setEditForm((prev) => ({ ...prev, director_nombre: e.target.value }))
                    }
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-[#0F172A] mb-1">
                    Teléfono
                  </label>
                  <input
                    type="text"
                    value={editForm.telefono}
                    onChange={(e) =>
                      setEditForm((prev) => ({ ...prev, telefono: e.target.value }))
                    }
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-[#0F172A] mb-1">
                    Plan SaaS
                  </label>
                  <select
                    value={editForm.plan}
                    onChange={(e) =>
                      setEditForm((prev) => ({ ...prev, plan: e.target.value }))
                    }
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7]"
                  >
                    {PLAN_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="flex justify-end gap-3 pt-4 border-t border-slate-200">
                <button
                  type="button"
                  onClick={() => setEditingInst(null)}
                  className="px-4 py-2 text-sm font-medium text-slate-600 bg-slate-100 hover:bg-slate-200 rounded-lg"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-4 py-2 text-sm font-semibold text-white bg-[#0284C7] hover:bg-sky-700 disabled:opacity-60 rounded-lg"
                >
                  {submitting ? 'Guardando...' : 'Guardar Cambios'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {deletingInst && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm">
          <div className="w-full max-w-md bg-white rounded-xl shadow-xl border border-slate-200">
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200">
              <h2 className="text-lg font-bold text-red-700">Eliminar institución</h2>
              <button
                type="button"
                onClick={() => setDeletingInst(null)}
                className="p-1 text-slate-400 hover:text-slate-600 rounded-md"
                aria-label="Cerrar eliminación"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-6 space-y-4">
              <p className="text-sm text-slate-600">
                Esta acción eliminará permanentemente el colegio, incluidos sus alumnos,
                personal y usuarios asociados. Esta operación no se puede deshacer.
              </p>
              <label className="block text-sm font-medium text-[#0F172A]">
                Escribe <strong>{deletingInst.nombre}</strong> para confirmar
                <input
                  type="text"
                  value={deleteConfirmation}
                  onChange={(e) => setDeleteConfirmation(e.target.value)}
                  className="mt-2 w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-red-500"
                />
              </label>
            </div>
            <div className="flex justify-end gap-3 px-6 py-4 border-t border-slate-200">
              <button
                type="button"
                onClick={() => setDeletingInst(null)}
                className="px-4 py-2 text-sm font-medium text-slate-600 bg-slate-100 rounded-lg"
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={handleDelete}
                disabled={submitting || deleteConfirmation !== deletingInst.nombre}
                className="px-4 py-2 text-sm font-semibold text-white bg-red-600 hover:bg-red-700 disabled:opacity-60 rounded-lg"
              >
                {submitting ? 'Eliminando...' : 'Eliminar Escuela'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
