import { useState } from 'react';
import { Outlet } from 'react-router-dom';
import { Menu } from 'lucide-react';
import { toast } from 'react-toastify';
import Sidebar from './Sidebar';
import BotonBuzonFlotante from '../buzon/BotonBuzonFlotante';
import OnboardingPlantelModal from '../onboarding/OnboardingPlantelModal';
import { useAuth } from '../../context/AuthContext';

export default function AdminLayout() {
  const [isCollapsed, setIsCollapsed] = useState(true);
  const [isMobileOpen, setIsMobileOpen] = useState(false);
  const [isSidebarHovered, setIsSidebarHovered] = useState(false);
  const { user } = useAuth();
  const isDemo = user?.rol?.toLowerCase() === 'demo';
  const sidebarExpanded = !isCollapsed || isSidebarHovered || isMobileOpen;
  const mensajeDemo = 'Modo Exhibición: esta función es solo de lectura para demostración.';

  const bloquearEnvio = (event) => {
    if (!isDemo) return;
    event.preventDefault();
    event.stopPropagation();
    toast.info(mensajeDemo);
  };

  const bloquearAccion = (event) => {
    if (!isDemo) return;
    const button = event.target.closest('button');
    if (!button) return;
    const label = [
      button.innerText,
      button.getAttribute('aria-label'),
      button.getAttribute('title'),
    ].filter(Boolean).join(' ');
    if (!/(eliminar|borrar|delete|guardar|save|actualizar|enviar|confirmar|restablecer|cambiar contraseña|activar|desactivar|responder)/i.test(label)) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    toast.info(mensajeDemo);
  };

  return (
    <div className="min-h-screen bg-gray-50">
      {isDemo && (
        <div className="fixed inset-x-0 top-0 z-50 border-b border-amber-300 bg-amber-100 px-4 py-2 text-center text-xs font-semibold text-amber-950 sm:text-sm">
          Modo Exhibición — Vista de demostración sin datos reales (Solo lectura)
        </div>
      )}
      <Sidebar
        isDemo={isDemo}
        isCollapsed={!sidebarExpanded}
        setIsCollapsed={setIsCollapsed}
        isMobileOpen={isMobileOpen}
        setIsMobileOpen={setIsMobileOpen}
        onMouseEnter={() => setIsSidebarHovered(true)}
        onMouseLeave={() => setIsSidebarHovered(false)}
      />
      <div
        className={`min-h-screen transition-[margin] duration-300 ${
          sidebarExpanded ? 'md:ml-72' : 'md:ml-20'
        }`}
      >
        <button
          type="button"
          onClick={() => setIsMobileOpen(true)}
          className={`fixed left-4 z-10 rounded-md bg-gray-900 p-2 text-white shadow md:hidden ${
            isDemo ? 'top-12' : 'top-4'
          }`}
          aria-label="Abrir menú"
        >
          <Menu className="h-5 w-5" />
        </button>
        <main
          onSubmitCapture={bloquearEnvio}
          onClickCapture={bloquearAccion}
          className={`min-h-screen bg-gray-50 p-6 md:p-8 ${isDemo ? 'pt-[4.5rem] md:pt-[4.5rem]' : 'pt-16'}`}
        >
          <Outlet />
          <BotonBuzonFlotante />
          <OnboardingPlantelModal />
        </main>
      </div>
    </div>
  );
}