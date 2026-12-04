import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertCircle, ArrowLeft, Briefcase, Check, Clock, RotateCcw, Save, School, User,
} from 'lucide-react';
import { toast } from 'react-toastify';
import {
  registrarPersonalPublico,
  validarTokenRegistroPersonal,
} from '../api/registroPublicoPersonal';

const CARGOS_ANTERIORES = {
  'Profesor / Docente': { value: 'Profesor', label: 'Profesor' },
  Obrero: { value: 'Obrero', label: 'Obrero' },
  'Cocinero / Madre Procesadora': { value: 'Cocinera', label: 'Cocinera' },
  Administrativo: { value: 'Administrativo', label: 'Administrativo' },
  Director: { value: 'Director (Directivo)', label: 'Director (Directivo)' },
  Subdirector: { value: 'Sub-Director (Directivo)', label: 'Sub-Director (Directivo)' },
  Coordinador: { value: 'Coordinador (Directivo)', label: 'Coordinador (Directivo)' },
};

const ESTADOS_CIVILES_ANTERIORES = ['Soltero', 'Casado', 'Divorciado', 'Viudo'];

const VALORES_INICIALES = {
  cedula: '',
  primer_nombre: '',
  segundo_nombre: '',
  primer_apellido: '',
  segundo_apellido: '',
  telefono: '',
  correo: '',
  direccion: '',
  fecha_nacimiento: '',
  estado_civil: '',
  numero_hijos: '',
  hijos: [],
  talla_zapato: '',
  talla_camisa: '',
  talla_pantalon: '',
  cargo: '',
  codigo_cargo: '',
  categoria: '',
  dependencia: '',
  codigo_dependencia: '',
  titulo: '',
  especialidad: '',
  fecha_ingreso_ministerio: '',
  fecha_ingreso_institucion: '',
};

const CAMPOS_CONFIRMACION = {
  personales: [
    ['cedula', 'Cédula de identidad'],
    ['primer_nombre', 'Primer nombre'],
    ['segundo_nombre', 'Segundo nombre'],
    ['primer_apellido', 'Primer apellido'],
    ['segundo_apellido', 'Segundo apellido'],
    ['telefono', 'Teléfono'],
    ['correo', 'Correo electrónico'],
    ['direccion', 'Dirección'],
    ['fecha_nacimiento', 'Fecha de nacimiento'],
    ['edad', 'Edad'],
    ['estado_civil', 'Estado civil'],
    ['numero_hijos', 'Número de hijos'],
    ['talla_zapato', 'Talla de zapato'],
    ['talla_camisa', 'Talla de camisa'],
    ['talla_pantalon', 'Talla de pantalón'],
  ],
  formacion: [
    ['titulo', 'Título'],
    ['especialidad', 'Especialidad'],
  ],
  laborales: [
    ['cargo', 'Cargo'],
    ['codigo_cargo', 'Código de cargo'],
    ['categoria', 'Categoría jerárquica'],
    ['dependencia', 'Dependencia'],
    ['codigo_dependencia', 'Código de dependencia'],
    ['fecha_ingreso_ministerio', 'Fecha de ingreso al Ministerio'],
    ['fecha_ingreso_institucion', 'Fecha de ingreso a la institución'],
    ['tiempo_servicio', 'Tiempo de servicio'],
  ],
};

function calcularAnios(fecha) {
  if (!fecha) return '';
  const [anio, mes, dia] = fecha.split('-').map(Number);
  if (!anio || !mes || !dia) return '';
  const hoy = new Date();
  const anios = hoy.getFullYear() - anio
    - (
      hoy.getMonth() + 1 < mes
      || (hoy.getMonth() + 1 === mes && hoy.getDate() < dia)
    );
  return anios >= 0 ? anios : '';
}

function Campo({
  label, name, value, onChange, error, required = false, className = '', ...props
}) {
  const inputId = `registro-personal-${name.replace(/\./g, '-')}`;
  return (
    <div className="space-y-1.5">
      <label htmlFor={inputId} className="block text-sm font-medium text-slate-700">
        {label}{required && <span className="ml-1 text-rose-600" aria-hidden="true">*</span>}
      </label>
      <input
        {...props}
        id={inputId}
        name={name}
        value={value ?? ''}
        onChange={(event) => onChange(event.target.value)}
        required={required}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? `${inputId}-error` : undefined}
        className={`w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 ${className}`}
      />
      {error && <p id={`${inputId}-error`} role="alert" className="text-xs text-rose-700">{error}</p>}
    </div>
  );
}

function CampoSelect({
  label, name, value, onChange, error, required = false, options, placeholder,
}) {
  const inputId = `registro-personal-${name}`;
  return (
    <div className="space-y-1.5">
      <label htmlFor={inputId} className="block text-sm font-medium text-slate-700">
        {label}{required && <span className="ml-1 text-rose-600" aria-hidden="true">*</span>}
      </label>
      <select
        id={inputId}
        name={name}
        value={value ?? ''}
        onChange={(event) => onChange(event.target.value)}
        required={required}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? `${inputId}-error` : undefined}
        className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
      >
        <option value="">{placeholder}</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>{option.label}</option>
        ))}
      </select>
      {error && <p id={`${inputId}-error`} role="alert" className="text-xs text-rose-700">{error}</p>}
    </div>
  );
}

function respuestaError(error) {
  const data = error.response?.data;
  if (!data) return error.message || 'No se pudo guardar el registro.';
  if (data.detail) return data.detail;
  const describir = (valor) => {
    if (Array.isArray(valor)) return valor.map(describir).filter(Boolean).join(' ');
    if (valor && typeof valor === 'object') {
      return Object.entries(valor)
        .map(([campo, mensaje]) => `${campo}: ${describir(mensaje)}`)
        .join('; ');
    }
    return String(valor || '');
  };
  return describir(data) || 'Verifique los datos y vuelva a intentarlo.';
}

function valorResumen(value) {
  if (value === null || value === undefined || value === '') return 'No indicado';
  if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
    const [anio, mes, dia] = value.split('-');
    return `${dia}/${mes}/${anio}`;
  }
  return String(value);
}

export default function RegistroPersonalPublico() {
  const { token } = useParams();
  const [verificando, setVerificando] = useState(true);
  const [enlaceConfig, setEnlaceConfig] = useState(null);
  const [errorValidacion, setErrorValidacion] = useState('');
  const [formData, setFormData] = useState(VALORES_INICIALES);
  const [erroresServidor, setErroresServidor] = useState({});
  const [guardando, setGuardando] = useState(false);
  const [registroResultado, setRegistroResultado] = useState(null);

  const cargoOpciones = useMemo(() => {
    if (Array.isArray(enlaceConfig?.cargo_opciones) && enlaceConfig.cargo_opciones.length) {
      return enlaceConfig.cargo_opciones;
    }
    return (enlaceConfig?.categorias_validas || [])
      .map((categoria) => CARGOS_ANTERIORES[categoria] || { value: categoria, label: categoria });
  }, [enlaceConfig]);

  const estadoCivilOpciones = (
    Array.isArray(enlaceConfig?.estado_civil_opciones) && enlaceConfig.estado_civil_opciones.length
      ? enlaceConfig.estado_civil_opciones
      : ESTADOS_CIVILES_ANTERIORES
  );

  useEffect(() => {
    let mounted = true;
    const verificarToken = async () => {
      try {
        setVerificando(true);
        const respuesta = await validarTokenRegistroPersonal(token);
        if (!mounted) return;
        setEnlaceConfig(respuesta.data);
        setErrorValidacion('');
      } catch (error) {
        if (!mounted) return;
        setEnlaceConfig(null);
        setErrorValidacion(
          error.response?.data?.detail
          || 'El enlace de registro de personal no es válido o está cerrado.',
        );
      } finally {
        if (mounted) setVerificando(false);
      }
    };

    if (token) {
      verificarToken();
    } else {
      setVerificando(false);
      setErrorValidacion('Token de registro de personal no proporcionado.');
    }
    return () => { mounted = false; };
  }, [token]);

  const handleInputChange = (campo, valor) => {
    setFormData((anterior) => ({ ...anterior, [campo]: valor }));
    setErroresServidor((anterior) => {
      const siguiente = { ...anterior };
      delete siguiente[campo];
      return siguiente;
    });
  };

  const agregarHijo = () => {
    if (formData.hijos.length >= Number(formData.numero_hijos || 0)) return;
    setFormData((anterior) => ({
      ...anterior,
      hijos: [...anterior.hijos, { primer_nombre: '', segundo_nombre: '', edad: '' }],
    }));
  };

  const actualizarHijo = (index, campo, valor) => {
    setFormData((anterior) => ({
      ...anterior,
      hijos: anterior.hijos.map((hijo, posicion) => (
        posicion === index ? { ...hijo, [campo]: valor } : hijo
      )),
    }));
    setErroresServidor((anterior) => {
      const siguiente = { ...anterior };
      delete siguiente.hijos;
      return siguiente;
    });
  };

  const quitarHijo = (index) => {
    setFormData((anterior) => ({
      ...anterior,
      hijos: anterior.hijos.filter((_, posicion) => posicion !== index),
    }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    const filasHijos = formData.hijos.filter((hijo) => (
      hijo.primer_nombre.trim() || hijo.segundo_nombre.trim() || hijo.edad !== ''
    ));
    const hijoIncompleto = filasHijos.some((hijo) => (
      !hijo.primer_nombre.trim() || hijo.edad === ''
    ));
    if (hijoIncompleto) {
      toast.warning('Complete el primer nombre y la edad de cada hijo agregado.');
      return;
    }

    const payload = {
      ...formData,
      cedula: formData.cedula.trim(),
      numero_hijos: formData.numero_hijos === '' ? null : Number(formData.numero_hijos),
      hijos: filasHijos.map((hijo) => ({
        ...hijo,
        edad: Number(hijo.edad),
      })),
    };
    delete payload.tipo_documento;

    try {
      setGuardando(true);
      setErroresServidor({});
      const respuesta = await registrarPersonalPublico(token, payload);
      setRegistroResultado(respuesta.data);
      toast.success('¡Registro de personal guardado con éxito!');
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (error) {
      const data = error.response?.data;
      if (data && typeof data === 'object' && !Array.isArray(data)) {
        setErroresServidor(data);
      }
      toast.error(respuestaError(error));
    } finally {
      setGuardando(false);
    }
  };

  const handleRegistrarOtro = () => {
    setRegistroResultado(null);
    setErroresServidor({});
    setFormData(VALORES_INICIALES);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  if (verificando) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
        <div className="w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm">
          <Clock className="mx-auto mb-3 h-10 w-10 animate-spin text-blue-600" />
          <h2 className="text-base font-semibold text-slate-800">Verificando enlace</h2>
          <p className="mt-1 text-xs text-slate-500">Validando acceso al registro institucional...</p>
        </div>
      </div>
    );
  }

  if (!enlaceConfig || !enlaceConfig.activo || errorValidacion) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-8">
        <div className="w-full max-w-md rounded-2xl border border-slate-100 bg-white p-8 text-center shadow-lg">
          <AlertCircle className="mx-auto mb-5 h-12 w-12 text-rose-600" />
          <h1 className="mb-2 text-2xl font-bold text-slate-800">Enlace no disponible</h1>
          <p className="mb-6 text-slate-600">
            {errorValidacion || 'Este enlace está cerrado o no es válido.'}
          </p>
          <Link to="/" className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-6 py-3 font-medium text-white hover:bg-blue-700">
            <ArrowLeft className="h-4 w-4" /> Volver al inicio
          </Link>
        </div>
      </div>
    );
  }

  const resultado = registroResultado?.datos || {};
  const errores = (campo) => {
    const error = erroresServidor[campo];
    if (!error) return '';
    if (Array.isArray(error)) {
      return error.map((item) => (typeof item === 'object' ? respuestaError({ item }) : String(item))).join(' ');
    }
    return String(error);
  };
  const errorHijo = (index, campo) => {
    const erroresHijos = erroresServidor.hijos;
    if (!Array.isArray(erroresHijos)) return '';
    const error = erroresHijos[index]?.[campo];
    return Array.isArray(error) ? error.join(' ') : String(error || '');
  };

  return (
    <div className="min-h-screen bg-slate-50 pb-16 text-slate-800">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white shadow-sm">
        <div className="mx-auto flex max-w-5xl items-center gap-3 px-4 py-4">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-indigo-600 text-white">
            <User className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">Registro público</p>
            <h1 className="truncate text-lg font-bold text-slate-900">
              {enlaceConfig.nombre_institucion || 'Registro de Personal Institucional'}
            </h1>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-4xl space-y-6 px-4 py-6">
        {registroResultado ? (
          <section className="rounded-2xl border border-emerald-200 bg-white p-5 shadow-sm sm:p-7">
            <div className="mb-6 flex items-start gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-emerald-600 text-white">
                <Check className="h-5 w-5" />
              </span>
              <div>
                <h2 className="text-lg font-bold text-emerald-900">Registro guardado correctamente</h2>
                <p className="mt-1 text-sm text-emerald-800">
                  Se registraron los datos de <strong>{registroResultado.nombre_completo}</strong>.
                </p>
              </div>
            </div>

            {[
              ['Datos personales y de contacto', CAMPOS_CONFIRMACION.personales],
              ['Formación académica', CAMPOS_CONFIRMACION.formacion],
              ['Datos laborales e institucionales', CAMPOS_CONFIRMACION.laborales],
            ].map(([titulo, campos]) => (
              <section key={titulo} className="mb-5 rounded-xl border border-slate-200 p-4">
                <h3 className="mb-3 font-semibold text-slate-800">{titulo}</h3>
                <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
                  {campos.map(([campo, etiqueta]) => (
                    <div key={campo}>
                      <dt className="text-xs text-slate-500">{etiqueta}</dt>
                      <dd className="break-words text-sm font-medium text-slate-800">
                        {valorResumen(resultado[campo])}
                      </dd>
                    </div>
                  ))}
                </dl>
              </section>
            ))}

            <section className="mb-5 rounded-xl border border-slate-200 p-4">
              <h3 className="mb-3 font-semibold text-slate-800">Datos de los hijos</h3>
              {resultado.hijos?.length ? (
                <ul className="space-y-2">
                  {resultado.hijos.map((hijo, index) => (
                    <li key={`${hijo.primer_nombre}-${index}`} className="text-sm">
                      {hijo.primer_nombre} {hijo.segundo_nombre || ''} — Edad: {hijo.edad}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-slate-500">No se registraron datos de hijos.</p>
              )}
            </section>

            <button
              type="button"
              onClick={handleRegistrarOtro}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
            >
              <RotateCcw className="h-4 w-4" /> Registrar otra persona
            </button>
          </section>
        ) : (
          <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
            <div className="bg-gradient-to-r from-indigo-900 to-indigo-800 p-5 text-white sm:p-6">
              <div className="flex items-center gap-3">
                <School className="h-7 w-7" />
                <div>
                  <h2 className="text-xl font-bold">Ficha de Registro de Personal</h2>
                  <p className="mt-1 text-sm text-indigo-100">
                    Complete los datos solicitados por la ficha institucional.
                  </p>
                </div>
              </div>
            </div>

            {erroresServidor.detail && (
              <div role="alert" className="mx-4 mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800 sm:mx-6">
                {errores('detail')}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-6 p-4 sm:p-6">
              <section className="space-y-4">
                <div>
                  <h3 className="flex items-center gap-2 text-base font-bold text-slate-900">
                    <User className="h-5 w-5 text-indigo-600" /> 1. Datos personales y de contacto
                  </h3>
                  <p className="mt-1 text-xs text-slate-500">Los campos con * son obligatorios.</p>
                </div>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <Campo label="Cédula de identidad" name="cedula" value={formData.cedula} onChange={(v) => handleInputChange('cedula', v)} error={errores('cedula')} required maxLength={20} placeholder="V-12345678" />
                  <Campo label="Teléfono" name="telefono" type="tel" value={formData.telefono} onChange={(v) => handleInputChange('telefono', v)} error={errores('telefono')} maxLength={20} placeholder="0412-1234567" />
                  <Campo label="Primer nombre" name="primer_nombre" value={formData.primer_nombre} onChange={(v) => handleInputChange('primer_nombre', v)} error={errores('primer_nombre')} required maxLength={100} />
                  <Campo label="Segundo nombre" name="segundo_nombre" value={formData.segundo_nombre} onChange={(v) => handleInputChange('segundo_nombre', v)} error={errores('segundo_nombre')} maxLength={100} />
                  <Campo label="Primer apellido" name="primer_apellido" value={formData.primer_apellido} onChange={(v) => handleInputChange('primer_apellido', v)} error={errores('primer_apellido')} required maxLength={100} />
                  <Campo label="Segundo apellido" name="segundo_apellido" value={formData.segundo_apellido} onChange={(v) => handleInputChange('segundo_apellido', v)} error={errores('segundo_apellido')} maxLength={100} />
                  <Campo label="Correo electrónico" name="correo" type="email" value={formData.correo} onChange={(v) => handleInputChange('correo', v)} error={errores('correo')} maxLength={200} placeholder="correo@ejemplo.com" />
                  <Campo label="Dirección" name="direccion" value={formData.direccion} onChange={(v) => handleInputChange('direccion', v)} error={errores('direccion')} />
                  <Campo label="Fecha de nacimiento" name="fecha_nacimiento" type="date" value={formData.fecha_nacimiento} onChange={(v) => handleInputChange('fecha_nacimiento', v)} error={errores('fecha_nacimiento')} />
                  <Campo label="Edad (calculada)" name="edad-calculada" value={calcularAnios(formData.fecha_nacimiento)} readOnly className="bg-slate-50" onChange={() => {}} />
                  <CampoSelect
                    label="Estado civil"
                    name="estado_civil"
                    value={formData.estado_civil}
                    onChange={(v) => handleInputChange('estado_civil', v)}
                    error={errores('estado_civil')}
                    options={estadoCivilOpciones.map((opcion) => ({ value: opcion, label: opcion }))}
                    placeholder="Seleccionar"
                  />
                  <Campo label="Número de hijos" name="numero_hijos" type="number" min="0" step="1" value={formData.numero_hijos} onChange={(v) => handleInputChange('numero_hijos', v)} error={errores('numero_hijos')} />
                  <Campo label="Talla de zapato" name="talla_zapato" value={formData.talla_zapato} onChange={(v) => handleInputChange('talla_zapato', v)} error={errores('talla_zapato')} maxLength={20} />
                  <Campo label="Talla de camisa" name="talla_camisa" value={formData.talla_camisa} onChange={(v) => handleInputChange('talla_camisa', v)} error={errores('talla_camisa')} maxLength={20} />
                  <Campo label="Talla de pantalón" name="talla_pantalon" value={formData.talla_pantalon} onChange={(v) => handleInputChange('talla_pantalon', v)} error={errores('talla_pantalon')} maxLength={20} />
                </div>

                <div className="rounded-xl border border-slate-200 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h4 className="font-semibold text-slate-800">Datos de los hijos</h4>
                      <p className="text-xs text-slate-500">Agregue los detalles que desee registrar.</p>
                    </div>
                    <button
                      type="button"
                      onClick={agregarHijo}
                      disabled={formData.hijos.length >= Number(formData.numero_hijos || 0)}
                      className="rounded-lg border border-indigo-200 px-3 py-2 text-sm font-medium text-indigo-700 hover:bg-indigo-50 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      Agregar hijo
                    </button>
                  </div>
                  {typeof erroresServidor.hijos === 'string' && (
                    <p role="alert" className="mt-2 text-sm text-rose-700">{erroresServidor.hijos}</p>
                  )}
                  {formData.hijos.map((hijo, index) => (
                    <div key={`hijo-${index}`} className="mt-4 grid grid-cols-1 items-end gap-3 border-t border-slate-100 pt-4 sm:grid-cols-4">
                      <Campo label={`Hijo ${index + 1}: primer nombre`} name={`hijos.${index}.primer_nombre`} value={hijo.primer_nombre} onChange={(v) => actualizarHijo(index, 'primer_nombre', v)} error={errorHijo(index, 'primer_nombre')} maxLength={100} />
                      <Campo label="Segundo nombre" name={`hijos.${index}.segundo_nombre`} value={hijo.segundo_nombre} onChange={(v) => actualizarHijo(index, 'segundo_nombre', v)} maxLength={100} />
                      <Campo label="Edad" name={`hijos.${index}.edad`} type="number" min="0" max="120" step="1" value={hijo.edad} onChange={(v) => actualizarHijo(index, 'edad', v)} error={errorHijo(index, 'edad')} />
                      <button type="button" onClick={() => quitarHijo(index)} className="rounded-lg px-3 py-2 text-sm text-rose-700 hover:bg-rose-50">
                        Quitar
                      </button>
                    </div>
                  ))}
                </div>
              </section>

              <section className="space-y-4 border-t border-slate-200 pt-6">
                <h3 className="flex items-center gap-2 text-base font-bold text-slate-900">
                  <School className="h-5 w-5 text-indigo-600" /> 2. Formación académica
                </h3>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <Campo label="Título obtenido" name="titulo" value={formData.titulo} onChange={(v) => handleInputChange('titulo', v)} error={errores('titulo')} maxLength={200} />
                  <Campo label="Especialidad" name="especialidad" value={formData.especialidad} onChange={(v) => handleInputChange('especialidad', v)} error={errores('especialidad')} maxLength={200} />
                </div>
              </section>

              <section className="space-y-4 border-t border-slate-200 pt-6">
                <h3 className="flex items-center gap-2 text-base font-bold text-slate-900">
                  <Briefcase className="h-5 w-5 text-indigo-600" /> 3. Datos laborales e institucionales
                </h3>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <CampoSelect
                    label="Cargo"
                    name="cargo"
                    value={formData.cargo}
                    onChange={(v) => handleInputChange('cargo', v)}
                    error={errores('cargo')}
                    required
                    options={cargoOpciones}
                    placeholder="Seleccionar cargo"
                  />
                  <Campo label="Código de cargo" name="codigo_cargo" value={formData.codigo_cargo} onChange={(v) => handleInputChange('codigo_cargo', v)} error={errores('codigo_cargo')} maxLength={50} />
                  <Campo label="Categoría jerárquica" name="categoria" value={formData.categoria} onChange={(v) => handleInputChange('categoria', v)} error={errores('categoria')} maxLength={50} />
                  <Campo label="Dependencia" name="dependencia" value={formData.dependencia} onChange={(v) => handleInputChange('dependencia', v)} error={errores('dependencia')} maxLength={150} />
                  <Campo label="Código de dependencia" name="codigo_dependencia" value={formData.codigo_dependencia} onChange={(v) => handleInputChange('codigo_dependencia', v)} error={errores('codigo_dependencia')} maxLength={50} />
                  <Campo label="Fecha de ingreso al Ministerio" name="fecha_ingreso_ministerio" type="date" value={formData.fecha_ingreso_ministerio} onChange={(v) => handleInputChange('fecha_ingreso_ministerio', v)} error={errores('fecha_ingreso_ministerio')} />
                  <Campo label="Fecha de ingreso a la institución" name="fecha_ingreso_institucion" type="date" value={formData.fecha_ingreso_institucion} onChange={(v) => handleInputChange('fecha_ingreso_institucion', v)} error={errores('fecha_ingreso_institucion')} />
                  <Campo label="Tiempo de servicio (calculado)" name="tiempo-servicio-calculado" value={calcularAnios(formData.fecha_ingreso_institucion)} readOnly className="bg-slate-50" onChange={() => {}} />
                </div>
              </section>

              <div className="rounded-lg border border-indigo-100 bg-indigo-50 p-3 text-sm text-indigo-800">
                La cédula debe ser única en el plantel. Los datos se conservan en el formulario si el servidor solicita corregir algo.
              </div>
              <button
                type="submit"
                disabled={guardando}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-6 py-3 font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:cursor-wait disabled:opacity-60"
              >
                {guardando ? <><Clock className="h-4 w-4 animate-spin" /> Guardando...</> : <><Save className="h-4 w-4" /> Registrar personal</>}
              </button>
            </form>
          </section>
        )}
      </main>
      <footer className="mx-auto flex max-w-4xl flex-wrap items-center justify-center gap-2 px-4 text-xs text-slate-500">
        <span>Formulario público institucional protegido por token.</span>
      </footer>
    </div>
  );
}
