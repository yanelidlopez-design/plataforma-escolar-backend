import LogoSistema from '../LogoSistema';

export default function PublicLayout({
  children,
  subtitle,
  institutionName,
  badge = null,
  rightContent = null,
}) {
  return (
    <div className="min-h-screen bg-[#F8FAFC] flex flex-col">
      <header className="bg-white border-b border-slate-200 shadow-xs">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 py-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <LogoSistema variant="navbar" onlyIcon={true} />
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                {subtitle && (
                  <span className="text-xs font-bold uppercase tracking-wider text-[#0284C7]">
                    {subtitle}
                  </span>
                )}
                {badge && <span>{badge}</span>}
              </div>
              <h1 className="text-lg sm:text-xl font-extrabold text-[#0F172A] leading-tight">
                {institutionName}
              </h1>
            </div>
          </div>
          {rightContent && <div>{rightContent}</div>}
        </div>
      </header>
      <main className="flex-1 w-full max-w-5xl mx-auto px-4 sm:px-6 py-6 sm:py-8">
        {children}
      </main>
      <footer className="py-6 text-center text-xs text-slate-400">
        © 2026 Gestión Académica y Administrativa Escolar · Portal Institucional
      </footer>
    </div>
  );
}