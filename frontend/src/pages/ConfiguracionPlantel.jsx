import { useEffect, useState } from 'react';
import { toast } from 'react-toastify';
import { Building2 } from 'lucide-react';
import FormularioDatosPlantel from '../components/institucion/FormularioDatosPlantel';
import { actualizarMiInstitucion, getMiInstitucion } from '../api/institucion';
import { useAuth } from '../context/AuthContext';

export default function ConfiguracionPlantel() {
  const { actualizarNombreInstitucion } = useAuth();
  const [values, setValues] = useState(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    getMiInstitucion()
      .then(({ data }) => setValues(data))
      .catch(() => toast.error('No se pudieron cargar los datos del plantel.'))
      .finally(() => setLoading(false));
  }, []);

  const handleChange = (name, value) => {
    setValues((current) => ({ ...current, [name]: value }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setSubmitting(true);
    try {
      const { data } = await actualizarMiInstitucion(values);
      setValues(data);
      actualizarNombreInstitucion(data.nombre);
      toast.success('Configuración del plantel guardada.');
    } catch (error) {
      toast.error(error.response?.data?.detail || 'No se pudo guardar la configuración.');
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return <div className="text-sm text-slate-500">Cargando configuración del plantel...</div>;
  }

  if (!values) return null;

  return (
    <div className="max-w-4xl space-y-6">
      <div className="flex items-center gap-3">
        <Building2 className="w-7 h-7 text-[#0284C7]" />
        <div>
          <h1 className="text-2xl font-bold text-[#0F172A]">Configuración Plantel</h1>
          <p className="text-sm text-slate-500">Datos legales utilizados en reportes y documentos oficiales.</p>
        </div>
      </div>
      <form onSubmit={handleSubmit} className="p-6 space-y-6 bg-white border border-slate-200 rounded-xl shadow-sm">
        <FormularioDatosPlantel values={values} onChange={handleChange} />
        <div className="flex justify-end pt-4 border-t border-slate-200">
          <button type="submit" disabled={submitting} className="px-4 py-2 text-sm font-semibold text-white bg-[#0284C7] rounded-lg disabled:opacity-60">
            {submitting ? 'Guardando...' : 'Guardar Configuración'}
          </button>
        </div>
      </form>
    </div>
  );
}
