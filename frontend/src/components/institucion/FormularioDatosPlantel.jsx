const FIELD_OPTIONS = [
  { name: 'nombre', label: 'Nombre oficial', block: 'plantel' },
  { name: 'codigo_dea', label: 'Código DEA', block: 'plantel' },
  { name: 'codigo_plantel', label: 'Código Plantel', block: 'plantel' },
  { name: 'codigo_estadistico', label: 'Código Estadístico', block: 'plantel' },
  { name: 'telefono', label: 'Teléfono', block: 'plantel' },
  { name: 'municipio', label: 'Municipio', block: 'autoridades' },
  { name: 'parroquia', label: 'Parroquia', block: 'autoridades' },
  { name: 'cdce_estadal', label: 'CDCE Estadal', block: 'autoridades' },
  { name: 'director_nombre', label: 'Nombre del Director(a)', block: 'autoridades' },
  { name: 'director_cedula', label: 'Cédula del Director(a)', block: 'autoridades' },
  { name: 'director_cdce_nombre', label: 'Autoridad CDCE', block: 'autoridades' },
  { name: 'director_cdce_cedula', label: 'Cédula Autoridad CDCE', block: 'autoridades' },
];

export default function FormularioDatosPlantel({ values, onChange, disabled = false }) {
  const fieldsFor = (block) => FIELD_OPTIONS.filter((field) => field.block === block);
  const inputClass =
    'mt-1 w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0284C7] disabled:bg-slate-100';

  return (
    <div className="space-y-6">
      {[
        ['plantel', '1. Identificación del Plantel'],
        ['autoridades', '2. Ubicación y Autoridades'],
      ].map(([block, title]) => (
        <section key={block} className="space-y-3">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[#0284C7] border-b border-slate-100 pb-2">
            {title}
          </h3>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {fieldsFor(block).map((field) => (
              <label
                key={field.name}
                className={field.name === 'nombre' ? 'sm:col-span-2 text-sm font-medium text-[#0F172A]' : 'text-sm font-medium text-[#0F172A]'}
              >
                {field.label}
                <input
                  type="text"
                  value={values[field.name] || ''}
                  onChange={(event) => onChange(field.name, event.target.value)}
                  disabled={disabled}
                  className={inputClass}
                />
              </label>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
