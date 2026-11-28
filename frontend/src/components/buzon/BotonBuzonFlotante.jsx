import { useState } from 'react';
import {
  MessageCircle,
  AlertTriangle,
  AlertCircle,
  Send,
  X,
  Mail,
} from 'lucide-react';
import Modal from '../common/Modal';
import {
  enviarReporteBuzon,
  reportarErrorSistema,
} from '../../api/buzon';

const TIPOS = [
  { valor: 'SUGERENCIA', label: 'Sugerencia de Mejora', icon: Mail },
  { valor: 'AVERIA', label: 'Reporte de Avería / Falla', icon: AlertTriangle },
  { valor: 'ERROR_SISTEMA', label: 'Error de Datos / Sistema', icon: AlertCircle },
];

export default function BotonBuzonFlotante() {
  const [abierto, setAbierto] = useState(false);
  const [tipo, setTipo] = useState('SUGERENCIA');
  const [asunto, setAsunto] = useState('');
  const [descripcion, setDescripcion] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [exito, setExito] = useState(false);
  const [error, setError] = useState('');

  const handleEnviar = async (e) => {
    e.preventDefault();
    if (!asunto.trim() || !descripcion.trim()) {
      setError('Asunto y descripción son obligatorios.');
      return;
    }
    setEnviando(true);
    setError('');
    try {
      const payload = {
        tipo,
        asunto: asunto.trim(),
        descripcion: descripcion.trim(),
        url_origen: window.location.href,
        traza_error: `User-Agent: ${navigator.userAgent}\nPantalla: ${window.location.href}\nFecha: ${new Date().toISOString()}`,
      };
      await enviarReporteBuzon(payload);
      setExito(true);
      setAsunto('');
      setDescripcion('');
      setTipo('SUGERENCIA');
    } catch (err) {
      setError(
        err.response?.data?.detail ||
        err.response?.data?.error ||
        'No se pudo enviar el reporte. Intente nuevamente.'
      );
    } finally {
      setEnviando(false);
    }
  };

  const handleCerrarExito = () => {
    setExito(false);
    setAbierto(false);
  };

  if (exito) {
    return (
      <Modal isOpen={abierto} onClose={handleCerrarExito} title="Reporte enviado">
        <div className="flex flex-col items-center justify-center text-center p-6">
          <div className="w-12 h-12 bg-green-100 rounded-full flex items-center justify-center mb-4">
            <MessageCircle className="w-6 h-6 text-green-600" />
          </div>
          <h3 className="text-lg font-semibold text-gray-900 mb-2">
            ¡Gracias por tu reporte!
          </h3>
          <p className="text-gray-600 text-sm mb-6">
            Tu mensaje ha sido enviado al equipo de soporte.
          </p>
          <button
            onClick={handleCerrarExito}
            className="flex items-center gap-2 bg-primary-600 text-white px-4 py-2 rounded hover:bg-primary-700 transition-colors"
          >
            <X className="w-4 h-4" /> Cerrar
          </button>
        </div>
      </Modal>
    );
  }

  return (
    <>
      <button
        onClick={() => setAbierto(true)}
        className="fixed bottom-6 right-6 z-50 bg-primary-600 text-white p-3 rounded-full shadow-lg hover:bg-primary-700 transition-all transform hover:scale-105 focus:outline-none focus:ring-2 focus:ring-primary-500 focus:ring-offset-2"
        aria-label="Buzón de soporte - Reportar falla o sugerencia"
        title="Buzón de Soporte"
      >
        <MessageCircle className="w-6 h-6" />
        <span className="absolute -top-2 -right-2 bg-red-500 text-white text-xs font-bold rounded-full h-5 w-5 flex items-center justify-center">
          !
        </span>
      </button>

      <Modal isOpen={abierto} onClose={() => setAbierto(false)} title="Buzón de Soporte">
        <div className="space-y-4">
          <p className="text-sm text-gray-600">
            Selecciona el tipo de reporte y completa los detalles.
          </p>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
            {TIPOS.map((t) => {
              const Icon = t.icon;
              const seleccionado = tipo === t.valor;
              return (
                <button
                  key={t.valor}
                  onClick={() => setTipo(t.valor)}
                  className={`flex flex-col items-center justify-center p-3 rounded-lg border transition-all ${
                    seleccionado
                      ? 'bg-primary-50 border-primary-600 text-primary-600'
                      : 'bg-gray-50 border-gray-200 text-gray-600 hover:border-gray-300'
                  }`}
                >
                  <Icon className={`w-5 h-5 mb-1`} />
                  <span className="text-xs font-medium">{t.label}</span>
                </button>
              );
            })}
          </div>

          <form onSubmit={handleEnviar} className="space-y-3">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">
                Asunto
              </label>
              <input
                type="text"
                value={asunto}
                onChange={(e) => setAsunto(e.target.value)}
                placeholder="Ej: Error al cargar notas del alumno"
                className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-2 focus:ring-primary-500 focus:border-primary-500 outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">
                Descripción detallada
              </label>
              <textarea
                value={descripcion}
                onChange={(e) => setDescripcion(e.target.value)}
                rows={4}
                placeholder="Describe lo que ocurrió, qué esperabas y qué pasó realmente..."
                className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-2 focus:ring-primary-500 focus:border-primary-500 outline-none"
              />
            </div>

            <p className="text-xs text-gray-400">
              Se enviará automáticamente: URL actual, tipo de navegador y fecha.
            </p>

            {error && (
              <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={enviando}
              className="w-full flex items-center justify-center gap-2 bg-primary-600 text-white px-4 py-2 rounded hover:bg-primary-700 disabled:opacity-60 disabled:cursor-not-allowed transition-colors text-sm font-medium"
            >
              <Send className="w-4 h-4" />
              {enviando ? 'Enviando...' : 'Enviar Reporte'}
            </button>
          </form>
        </div>
      </Modal>
    </>
  );
}
