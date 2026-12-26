import { Routes, Route, Navigate } from 'react-router-dom';
import { useAuth } from './context/AuthContext';
import AdminLayout from './components/layout/AdminLayout';
import Dashboard from './pages/Dashboard';
import Alumnos from './pages/Alumnos';
import Personal from './pages/Personal';
import Asistencia from './pages/Asistencia';
import Calificaciones from './pages/Calificaciones';
import ConfiguracionEnlace from './pages/ConfiguracionEnlace';
import Reportes from './pages/Reportes';
import BuzonAdmin from './pages/BuzonAdmin';
import InstitucionesSaaS from './pages/InstitucionesSaaS';
import ConfiguracionPlantel from './pages/ConfiguracionPlantel';
import Login from './pages/Login';
import RecuperarContrasena from './pages/RecuperarContrasena';
import InscripcionExterna from './pages/InscripcionExterna';
import AsistenciaPublica from './pages/AsistenciaPublica';
import RegistroPersonalPublico from './pages/RegistroPersonalPublico';
import CalificacionPublica from './pages/CalificacionPublica';
import UrlExternaPublica from './components/urlsExternas/UrlExternaPublica';
import { getValidStoredAccessToken } from './utils/authSession';

/**
 * App - Componente raíz con las rutas de la aplicación.
 * - Rutas públicas: /login, /recuperar-contrasena, /inscripcion-externa/:token, /asistencia-publica/:token
 * - Rutas protegidas: /admin/dashboard/* (requieren autenticación JWT)
 */
function ProtectedRoute({ children }) {
  const { isAuthenticated, loading } = useAuth();

  if (loading) {
    return null;
  }

  const accessToken = getValidStoredAccessToken();
  if (!accessToken || !isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  return children;
}

function SuperAdminRoute({ children }) {
  const { user, loading } = useAuth();

  if (loading) {
    return null;
  }

  if (user?.es_superadmin !== true) {
    return <Navigate to="/admin/dashboard" replace />;
  }

  return children;
}

function App() {
  const { isAuthenticated, loading } = useAuth();

  // Mientras se verifica el token, no renderizamos nada (o un loader)
  if (loading) {
    return null;
  }

  return (
    <Routes>
      {/* Rutas públicas de autenticación */}
      <Route path="/login" element={<Login />} />
      <Route path="/recuperar-contrasena" element={<RecuperarContrasena />} />

      {/* Rutas públicas para formularios externos (accesibles sin login) */}
      <Route path="/externo/:slug" element={<UrlExternaPublica />} />
      <Route path="/inscripcion-externa/:token" element={<InscripcionExterna />} />
      <Route path="/asistencia-publica/:token" element={<AsistenciaPublica />} />
      <Route path="/asistencia/:token" element={<AsistenciaPublica />} />
      <Route path="/registro-personal/:token" element={<RegistroPersonalPublico />} />
      <Route path="/calificaciones-publica/:token" element={<CalificacionPublica />} />

      {/* Rutas protegidas del panel admin bajo /admin/dashboard/* */}
      <Route
        path="/admin/dashboard/*"
        element={<ProtectedRoute><AdminLayout /></ProtectedRoute>}
      >
        <Route index element={<Dashboard />} />
        <Route path="alumnos" element={<Alumnos />} />
        <Route path="personal" element={<Personal />} />
        <Route path="asistencia" element={<Asistencia />} />
        <Route path="calificaciones" element={<Calificaciones />} />
        <Route path="configuracion-enlace" element={<ConfiguracionEnlace />} />
        <Route path="reportes" element={<Reportes />} />
        <Route path="configuracion-plantel" element={<ConfiguracionPlantel />} />
        <Route
          path="buzon"
          element={<SuperAdminRoute><BuzonAdmin /></SuperAdminRoute>}
        />
        <Route
          path="instituciones"
          element={<SuperAdminRoute><InstitucionesSaaS /></SuperAdminRoute>}
        />
      </Route>

      {/* Redirección raíz al dashboard si está autenticado, si no al login */}
      <Route
        path="/"
        element={
          isAuthenticated ? <Navigate to="/admin/dashboard" replace /> : <Navigate to="/login" replace />
        }
      />
    </Routes>
  );
}

export default App;