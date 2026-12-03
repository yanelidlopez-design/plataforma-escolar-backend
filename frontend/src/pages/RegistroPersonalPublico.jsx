import { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import {
  Clock, Check, CheckCircle, AlertCircle, Users, Save, RotateCcw, School,
  ArrowLeft, Mail, Phone, User, FileText, CreditCard,
} from 'lucide-react';
import { toast } from 'react-toastify';
import UrlCerradaView from '../components/urlsExternas/UrlCerradaView';
import {
  validarTokenRegistroPersonal,
  registrarPersonalPublico,
} from '../api/registroPublicoPersonal';

const CARGO_MAP = {
  'Profesor / Docente': 'Profesor',
  Obrero: 'Obrero',
  'Cocinero / Madre Procesadora': 'Cocinera',
  Administrativo: 'Administrativo',
  Director: 'Director (Directivo)',
  Subdirector: 'Sub-Director (Directivo)',
  Coordinador: 'Coordinador (Directivo)',
};

export default function RegistroPersonalPublico() {
  const { token } = useParams();
  const tokenValue = token;

  const [verificando, setVerificando] = useState(true);
  const [enlaceConfig, setEnlaceConfig] = useState(null);
  const [errorValidacion, setErrorValidacion] = useState(null);

  const [formData, setFormData] = useState({
    tipo_documento: 'V',
    cedula: '',
    primer_nombre: '',
    segundo_nombre: '',
    primer_apellido: '',
    segundo_apellido: '',
    telefono: '',
    correo: '',
    cargo: '',
    categoria: '',
  });

  const [guardando, setGuardando] = useState(false);
  const [guardadoExitoso, setGuardadoExitoso] = useState(false);
  const [registroResultado, setRegistroResultado] = useState(null);

  const categoriasValidas = Array.isArray(enlaceConfig?.categorias_validas)
    ? enlaceConfig.categorias_validas
    : [];

  useEffect(() => {
    let mounted = true;
    const verificarToken = async () => {
      try {
        setVerificando(true);
        const resp = await validarTokenRegistroPersonal(tokenValue);
        if (!mounted) return;
        setEnlaceConfig(resp.data);
        setErrorValidacion(null);
      } catch (err) {
        if (!mounted) return;
        console.error('Error al verificar token de registro de personal:', err);
        setEnlaceConfig(null);
        setErrorValidacion(
          err.response?.data?.detail ||
            'El enlace de registro de personal no es válido o está cerrado.'
        );
      } finally {
        if (mounted) setVerificando(false);
      }
    };

    if (tokenValue) {
      verificarToken();
    } else {
      setVerificando(false);
      setErrorValidacion('Token de registro de personal no proporcionado.');
    }

    return () => { mounted = false; };
  }, [tokenValue]);

  const handleInputChange = (campo, valor) => {
    setFormData((prev) => ({ ...prev, [campo]: valor }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!formData.cedula.trim()) {
      toast.warning('La cédula de identidad es obligatoria.');
      return;
    }
    if (!formData.primer_nombre.trim()) {
      toast.warning('El primer nombre es obligatorio.');
      return;
    }
    if (!formData.primer_apellido.trim()) {
      toast.warning('El primer apellido es obligatorio.');
      return;
    }
    if (!formData.cargo) {
      toast.warning('Seleccione una categoría/cargo.');
      return;
    }

    const payload = {
      cedula: formData.cedula.trim(),
      primer_nombre: formData.primer_nombre.trim(),
      segundo_nombre: formData.segundo_nombre.trim(),
      primer_apellido: formData.primer_apellido.trim(),
      segundo_apellido: formData.segundo_apellido.trim(),
      telefono: formData.telefono.trim(),
      correo: formData.correo.trim(),
      cargo: CARGO_MAP[formData.cargo] || formData.cargo,
      categoria: formData.categoria.trim() || undefined,
    };

    try {
      setGuardando(true);
      const res = await registrarPersonalPublico(tokenValue, payload);
      setRegistroResultado(res.data);
      setGuardadoExitoso(true);
      toast.success('¡Registro de personal guardado con éxito!');
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err) {
      console.error('Error al registrar personal:', err);
      const msg =
        err.response?.data?.detail ||
        'Error al guardar el registro. Verifique sus datos y reintente.';
      toast.error(msg);
    } finally {
      setGuardando(false);
    }
  };

  const handleRegistrarOtro = () => {
    setGuardadoExitoso(false);
    setRegistroResultado(null);
    setFormData((prev) => ({
      ...prev, cedula: '', primer_nombre: '', segundo_nombre: '',
      primer_apellido: '', segundo_apellido: '', telefono: '',
      correo: '', cargo: '', categoria: '',
    }));
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  if (verificando) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 px-4">
        <div className="text-center p-8 bg-white rounded-2xl shadow-sm border border-slate-200 max-w-sm w-full">
          <Clock className="w-10 h-10 text-blue-600 mb-3 animate-spin mx-auto" />
          <h2 className="text-base font-semibold text-slate-800">Verificando enlace</h2>
          <p className="text-xs text-slate-500 mt-1">
            Validando acceso al registro de personal institucional...
          </p>
        </div>
      </div>
    );
  }

  if (!enlaceConfig || !enlaceConfig.activo || errorValidacion) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 px-4 py-8">
        <div className="w-full max-w-md bg-white rounded-2xl shadow-lg border border-slate-100 p-8 text-center">
          <div className="w-16 h-16 rounded-full bg-rose-100 flex items-center justify-center mx-auto mb-6">
            <AlertCircle className="w-8 h-8 text-rose-600" />
          </div>
          <h1 className="text-2xl font-bold text-slate-800 mb-2">Enlace no disponible</h1>
          <p className="text-slate-600 mb-6">
            {errorValidacion ||
            'Este enlace de registro de personal ha expirado, fue desactivado o no es válido.'}
          </p>
          <p className="text-sm text-slate-500 mb-6">
            Por favor, comuníquese con la dirección del plantel educativo para solicitar un nuevo enlace de acceso.
          </p>
          <Link to="/" className="inline-flex items-center gap-2 bg-blue-600 text-white font-medium py-3 px-6 rounded-xl hover:bg-blue-700 transition shadow-sm">
            <ArrowLeft className="w-4 h-4" /> Volver al inicio
          </Link>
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
              <User className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600 bg-indigo-50 px-2 py-0.5 rounded-full border border-indigo-100">
                  Registro Público
                </span>
                <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse"></span>
                  Enlace Activo
                </span>
              </div>
              <h1 className="text-base sm:text-lg font-bold text-slate-900 truncate mt-0.5">
                {enlaceConfig.nombre_institucion || 'Registro de Personal Institucional'}
              </h1>
            </div>
          </div>
        </div>
      </header>

      {/* Contenido Principal */}
      <main className="max-w-2xl mx-auto px-4 py-6">
        {/* Banner de Confirmación de Registro */}
        {guardadoExitoso && (
          <div className="mb-6 p-4 sm:p-5 bg-emerald-50 border border-emerald-200 rounded-2xl shadow-xs">
            <div className="flex items-start gap-3">
              <div className="w-9 h-9 rounded-full bg-emerald-600 text-white flex items-center justify-center shrink-0">
                <Check className="w-5 h-5 stroke-[2.5]" />
              </div>
              <div className="flex-1 min-w-0">
                <h3 className="text-sm sm:text-base font-bold text-emerald-900">
                  ¡Registro de Personal Guardado Correctamente!
                </h3>
                <p className="text-xs sm:text-sm text-emerald-700 mt-0.5">
                  Los datos de <strong>{registroResultado?.nombre_completo}</strong> ({registroResultado?.cedula})
                  han sido registrados en el sistema escolar.
                </p>
                {registroResultado && (
                  <div className="mt-3 flex flex-wrap gap-2 text-xs">
                    <span className="bg-emerald-100 text-emerald-800 px-2.5 py-1 rounded-md font-medium">
                      Cargo: {registroResultado.cargo}
                    </span>
                  </div>
                )}
              </div>
            </div>
            <div className="mt-4 flex justify-end">
              <button
                onClick={handleRegistrarOtro}
                className="flex items-center gap-2 bg-indigo-600 text-white px-4 py-2 rounded-lg hover:bg-indigo-700 transition-colors text-sm font-medium"
              >
                <RotateCcw className="w-4 h-4" /> Registrar otra persona
              </button>
            </div>
          </div>
        )}

        {/* Formulario de Registro de Personal */}
        <section className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
          <div className="p-4 sm:p-5 bg-gradient-to-r from-indigo-900 to-indigo-800 text-white">
            <div className="flex items-center gap-3 mb-2">
              <School className="w-6 h-6" />
              <h2 className="text-lg sm:text-xl font-bold">Registro de Personal Institucional</h2>
            </div>
            <p className="text-xs text-indigo-200">
              Complete los datos del personal que desea registrar en el plantel.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="p-4 sm:p-5 space-y-4">
            {/* Información de Identidad */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="text-xs font-medium text-slate-700 flex items-center gap-1">
                  <FileText className="w-3 h-3 text-indigo-600 shrink-0" />
                  Tipo de Documento
                </label>
                <select
                  value={formData.tipo_documento}
                  onChange={(e) => handleInputChange('tipo_documento', e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none bg-white"
                >
                  <option value="V">Venezolano (V)</option>
                  <option value="E">Extranjero (E)</option>
                </select>
              </div>
              <div className="space-y-2">
                <label className="text-xs font-medium text-slate-700 flex items-center gap-1">
                  <CreditCard className="w-3 h-3 text-indigo-600 shrink-0" />
                  Número de Cédula
                </label>
                <input
                  type="text"
                  value={formData.cedula}
                  onChange={(e) => handleInputChange('cedula', e.target.value)}
                  placeholder="Ej: V-12345678"
                  className="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none bg-white"
                />
              </div>
            </div>

            {/* Nombres */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="text-xs font-medium text-slate-700 flex items-center gap-1">
                  <User className="w-3 h-3 text-indigo-600 shrink-0" />
                  Primer Nombre <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  value={formData.primer_nombre}
                  onChange={(e) => handleInputChange('primer_nombre', e.target.value)}
                  placeholder="Juan"
                  className="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none bg-white"
                />
              </div>
              <div className="space-y-2">
                <label className="text-xs font-medium text-slate-700 flex items-center gap-1">
                  <User className="w-3 h-3 text-indigo-600 shrink-0" />
                  Segundo Nombre
                </label>
                <input
                  type="text"
                  value={formData.segundo_nombre}
                  onChange={(e) => handleInputChange('segundo_nombre', e.target.value)}
                  placeholder="Carlos"
                  className="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none bg-white"
                />
              </div>
            </div>

            {/* Apellidos */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="text-xs font-medium text-slate-700 flex items-center gap-1">
                  <User className="w-3 h-3 text-indigo-600 shrink-0" />
                  Primer Apellido <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  value={formData.primer_apellido}
                  onChange={(e) => handleInputChange('primer_apellido', e.target.value)}
                  placeholder="Pérez"
                  className="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none bg-white"
                />
              </div>
              <div className="space-y-2">
                <label className="text-xs font-medium text-slate-700 flex items-center gap-1">
                  <User className="w-3 h-3 text-indigo-600 shrink-0" />
                  Segundo Apellido
                </label>
                <input
                  type="text"
                  value={formData.segundo_apellido}
                  onChange={(e) => handleInputChange('segundo_apellido', e.target.value)}
                  placeholder="García"
                  className="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none bg-white"
                />
              </div>
            </div>

            {/* Contacto */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="text-xs font-medium text-slate-700 flex items-center gap-1">
                  <Phone className="w-3 h-3 text-indigo-600 shrink-0" />
                  Teléfono
                </label>
                <input
                  type="tel"
                  value={formData.telefono}
                  onChange={(e) => handleInputChange('telefono', e.target.value)}
                  placeholder="0412-1234567"
                  className="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none bg-white"
                />
              </div>
              <div className="space-y-2">
                <label className="text-xs font-medium text-slate-700 flex items-center gap-1">
                  <Mail className="w-3 h-3 text-indigo-600 shrink-0" />
                  Correo Electrónico
                </label>
                <input
                  type="email"
                  value={formData.correo}
                  onChange={(e) => handleInputChange('correo', e.target.value)}
                  placeholder="nombre@ejemplo.com"
                  className="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none bg-white"
                />
              </div>
            </div>

            {/* Cargo / Categoría */}
            <div className="space-y-2">
              <label className="text-xs font-medium text-slate-700 flex items-center gap-1">
                <Users className="w-3 h-3 text-indigo-600 shrink-0" />
                Categoría / Cargo <span className="text-rose-500">*</span>
              </label>
              <select
                value={formData.cargo}
                onChange={(e) => handleInputChange('cargo', e.target.value)}
                className="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none bg-white"
              >
                <option value="">Seleccione una categoría...</option>
                {categoriasValidas.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </div>

            {/* Función / Especialidad */}
            <div className="space-y-2">
              <label className="text-xs font-medium text-slate-700 flex items-center gap-1">
                <FileText className="w-3 h-3 text-indigo-600 shrink-0" />
                Función o Especialidad
              </label>
                <input
                  type="text"
                  value={formData.categoria}
                  onChange={(e) => handleInputChange('categoria', e.target.value)}
                  placeholder="Ej: Docente de Matemática, Mecánico, Secretaria..."
                  className="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none bg-white"
                />
              </div>

            {/* Nota informativa */}
            <div className="bg-indigo-50 p-3 rounded-lg border border-indigo-100">
              <p className="text-xs text-indigo-700 flex items-start gap-2">
                <AlertCircle className="w-3 h-3 shrink-0 mt-0.5" />
                <span>
                  Los campos marcados con <span className="text-rose-500 font-medium">*</span>
                  son obligatorios. La cédula de identidad no debe estar ya registrada en el
                  plantel educativo.
                </span>
              </p>
            </div>

            {/* Botón de envío */}
            <button
              type="submit"
              disabled={guardando}
              className="w-full flex items-center justify-center gap-2 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-semibold px-6 py-3 rounded-xl transition shadow-md shadow-indigo-500/20"
            >
              {guardando ? (
                <>
                  <Clock className="w-4 h-4 animate-spin" /> Guardando Registro...
                </>
              ) : (
                <>
                  <Save className="w-4 h-4" /> Registrar Personal
                </>
              )}
            </button>
          </form>
        </section>
      </main>
    </div>
  );
}
