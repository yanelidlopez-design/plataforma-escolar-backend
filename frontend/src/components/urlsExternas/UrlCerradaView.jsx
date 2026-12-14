import { useNavigate, useParams } from 'react-router-dom';
import { ShieldAlert, ArrowLeft } from 'lucide-react';
import { clearStoredAuth } from '../../utils/authSession';

/**
 * UrlCerradaView - Vista pública limpia que se renderiza cuando una URL externa
 * está desactivada (OFF) o expirada.
 * Muestra el mensaje: "Este formulario se encuentra cerrado temporalmente".
 *
 * Recibe el slug por URL para mostrar qué formulario está cerrado.
 */
export default function UrlCerradaView() {
  const { slug } = useParams();
  const navigate = useNavigate();

  const irAlLogin = () => {
    clearStoredAuth();
    navigate('/login', { replace: true });
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50 px-4">
      <div className="w-full max-w-md text-center">
        <div className="flex flex-col items-center justify-center">
          <div className="w-16 h-16 rounded-full bg-red-100 flex items-center justify-center mb-6">
            <ShieldAlert className="w-8 h-8 text-red-600" />
          </div>

          <h1 className="text-2xl font-bold text-gray-900 mb-3">
            Enlace no disponible
          </h1>

          <p className="text-gray-600 mb-6">
            Este enlace ha vencido o no es válido. Comuníquese con la dirección del plantel para solicitar un nuevo enlace.
          </p>

          <button
            type="button"
            onClick={irAlLogin}
            className="btn-primary inline-flex items-center gap-2"
          >
            <ArrowLeft className="w-4 h-4" /> Ir al inicio de sesión
          </button>
        </div>
      </div>
    </div>
  );
}
