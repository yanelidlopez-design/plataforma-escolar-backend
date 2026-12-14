import { useId } from 'react';

export default function LogoSistema({
  variant = 'login',
  collapsed = false,
  className = '',
  onlyIcon = false,
}) {
  const uniqueId = useId();
  const bgGradId = `bgGrad-${uniqueId}`;
  const greenNodeId = `greenNode-${uniqueId}`;

  const iconSize = variant === 'login' ? 76 : 38;

  const Isotipo = (
    <svg
      width={iconSize}
      height={iconSize}
      viewBox="0 0 120 120"
      fill="none"
      xmlns="http://w3.org"
      className="shrink-0 select-none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={bgGradId} x1="0" y1="0" x2="120" y2="120" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#38BDF8" />
          <stop offset="100%" stopColor="#0284C7" />
        </linearGradient>
        <radialGradient id={greenNodeId} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#4ADE80" />
          <stop offset="100%" stopColor="#10B981" />
        </radialGradient>
      </defs>

      {/* Contenedor cuadrado redondeado */}
      <rect x="4" y="4" width="112" height="112" rx="28" fill={`url(#${bgGradId})`} />

      {/* Birrete blanco */}
      <path d="M60 24L98 41L60 58L22 41L60 24Z" fill="#FFFFFF" />
      <path
        d="M36 49.5V63.5C36 63.5 46 72 60 72C74 72 84 63.5 84 63.5V49.5L60 60.5L36 49.5Z"
        fill="#FFFFFF"
      />

      {/* Borla derecha */}
      <path d="M91 44V61" stroke="#FFFFFF" strokeWidth="3" strokeLinecap="round" />
      <path d="M88.5 61H93.5L95 72H87L88.5 61Z" fill="#FFFFFF" />

      {/* Líneas de conexión entre nodos */}
      <path
        d="M34 80L60 91L86 80"
        stroke="#FFFFFF"
        strokeWidth="3.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      {/* Nodos laterales blancos */}
      <circle cx="34" cy="80" r="6.5" fill="#FFFFFF" />
      <circle cx="86" cy="80" r="6.5" fill="#FFFFFF" />

      {/* Nodo central verde */}
      <circle
        cx="60"
        cy="91"
        r="10"
        fill={`url(#${greenNodeId})`}
        stroke="#BAE6FD"
        strokeWidth="2"
      />
    </svg>
  );

  if (onlyIcon) {
    return <>{Isotipo}</>;
  }

  if (variant === 'sidebar') {
    return (
      <div
        className={`flex items-center ${
          collapsed ? 'justify-center' : 'gap-3'
        } select-none ${className}`}
      >
        {Isotipo}
        {!collapsed && (
          <div className="flex flex-col leading-tight min-w-0">
            <span className="text-[13px] font-bold text-white tracking-tight">
              Gestión Académica
            </span>
            <span className="text-[11px] font-medium text-slate-300 leading-snug">
              y Administrativa Escolar
            </span>
          </div>
        )}
      </div>
    );
  }

  if (variant === 'navbar') {
    return (
      <div className={`flex items-center gap-3 select-none ${className}`}>
        {Isotipo}
        <span className="text-[#0F172A] font-bold text-sm leading-tight">
          Gestión Académica y Administrativa Escolar
        </span>
      </div>
    );
  }

  return (
    <div className={`flex flex-col items-center text-center select-none ${className}`}>
      {Isotipo}
      <h1 className="mt-4 text-xl sm:text-2xl font-extrabold text-[#0F172A] leading-tight tracking-tight max-w-xs">
        Gestión Académica y Administrativa Escolar
      </h1>
    </div>
  );
}