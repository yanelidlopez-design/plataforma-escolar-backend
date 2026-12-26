import { useEffect, useState } from 'react';
import { toast } from 'react-toastify';
import { X } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { actualizarMiInstitucion, getMiInstitucion } from '../../api/institucion';
import FormularioDatosPlantel from '../institucion/FormularioDatosPlantel';

const ROLES_PLANTEL = ['ADMINISTRADOR', 'DIRECTOR', 'SECRETARIO'];

export default function OnboardingPlantelModal() {
  const { user, actualizarNombreInstitucion } = useAuth();
  const [open, setOpen] = useState(false);
  const [values, setValues] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const rol = String(user?.rol || '').toUpperCase();
    const isDemo = String(user?.rol || '').toLowerCase() === 'demo';
    if (
      isDemo
      || user?.es_superadmin === true
      || !ROLES_PLANTEL.includes(rol)
      || sessionStorage.getItem('onboarding_plantel_pospuesto') === '1'
    ) {
      return;
    }

    getMiInstitucion()
      .then(({ data }) => {
        setValues(data);
        setOpen(data.configuracion_completa !== true);
      })
      .catch(() => {
        // No bloquear el panel si el endpoint no está disponible temporalmente.
      });
  }, [user]);

  if (!open || !values) return null;

  const handleChange = (name, value) => {
    setValues((current) => ({ ...current, [name]: value }));
  };

  const handleSave = async (event) => {
    event.preventDefault();
    setSubmitting(true);
    try {
      const { data } = await actualizarMiInstitucion(values);
      setValues(data);
      actualizarNombreInstitucion(data.nombre);
      toast.success('Datos del plantel actualizados.');
      setOpen(false);
    } catch (error) {
      toast.error(error.response?.data?.detail || 'No se pudieron guardar los datos.');
    } finally {
      setSubmitting(false);
    }
  };

  const postpone = () => {
    sessionStorage.setItem('onboarding_plantel_pospuesto', '1');
    setOpen(false);
  };

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4 bg-slate-900/70 backdrop-blur-sm">
      <div className="w-full max-w-3xl max-h-[92vh] overflow-y-auto bg-white rounded-xl shadow-xl">
        <div className="flex items-start justify-between gap-4 px-6 py-5 border-b border-slate-200">
          <div className="flex items-center gap-3">
            <svg width="52" height="52" viewBox="0 0 88 88" role="img" aria-label="GAAE">
              <rect width="88" height="88" rx="14" fill="#0284C7" />
              <path d="M17 32 L44 20 L71 32 L44 44 Z" fill="#fff" />
              <path d="M27 38 V53 C27 61 35 66 44 66 C53 66 61 61 61 53 V38 L44 46 Z" fill="#fff" />
            </svg>
            <div>
              <h2 className="text-lg font-bold text-[#0F172A]">¡Bienvenido a Gestión Académica y Administrativa Escolar!</h2>
              <p className="mt-1 text-sm text-slate-600">
                Completa los datos legales de tu plantel para generar boletas y constancias oficiales.
              </p>
            </div>
          </div>
          <button type="button" onClick={postpone} aria-label="Cerrar" className="p-1 text-slate-400">
            <X className="w-5 h-5" />
          </button>
        </div>
        <form onSubmit={handleSave} className="p-6 space-y-5">
          <FormularioDatosPlantel values={values} onChange={handleChange} />
          <div className="flex justify-end gap-3 pt-4 border-t border-slate-200">
            <button type="button" onClick={postpone} className="px-4 py-2 text-sm font-medium text-slate-600 bg-slate-100 rounded-lg">
              Completar más tarde
            </button>
            <button type="submit" disabled={submitting} className="px-4 py-2 text-sm font-semibold text-white bg-[#0284C7] rounded-lg disabled:opacity-60">
              {submitting ? 'Guardando...' : 'Guardar datos'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
