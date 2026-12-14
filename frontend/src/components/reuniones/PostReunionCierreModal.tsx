import React, { useState, useEffect } from 'react';
import { X, Sparkles, Upload, Save, Activity, CheckCircle2 } from 'lucide-react';
import { reunionesApi } from '../../api/reuniones';
import { invalidateAppCaches } from '../../api/queryClient';
import { DiagnosticoReunion } from '../../types';
import { DiagnosticoReunionModal } from './DiagnosticoReunionModal';

export interface PostReunionTarget {
  id: string;
  titulo: string;
  proyectoId?: string | null;
  proyectoNombre?: string | null;
  acta?: string;
  resultado?: string;
  compromisos?: string;
}

interface PostReunionCierreModalProps {
  isOpen: boolean;
  onClose: () => void;
  reunion: PostReunionTarget | null;
  isManagerOrHR?: boolean;
  onSaved?: () => void;
  onIrASnapshot?: (reunion: PostReunionTarget) => void;
}

const OPCIONES_RESULTADO = [
  {
    id: 'EXCELENTE',
    label: 'Muy Fructífera',
    sub: 'Acuerdos rápidos y cliente muy conforme',
    color: 'border-emerald-500 bg-emerald-50 text-emerald-900 ring-2 ring-emerald-200 shadow-xs font-bold',
    idle: 'border-gray-200 hover:border-emerald-300 text-gray-700 bg-white',
    dot: 'bg-emerald-500',
  },
  {
    id: 'BUENA',
    label: 'Constructiva',
    sub: 'Desarrollo normal y colaborativo',
    color: 'border-blue-500 bg-blue-50 text-blue-900 ring-2 ring-blue-200 shadow-xs font-bold',
    idle: 'border-gray-200 hover:border-blue-300 text-gray-700 bg-white',
    dot: 'bg-blue-500',
  },
  {
    id: 'FRICCION',
    label: 'Con Fricción',
    sub: 'Dudas, bloqueos o demoras en acuerdos',
    color: 'border-amber-500 bg-amber-50 text-amber-900 ring-2 ring-amber-200 shadow-xs font-bold',
    idle: 'border-gray-200 hover:border-amber-300 text-gray-700 bg-white',
    dot: 'bg-amber-500',
  },
  {
    id: 'CRITICA',
    label: 'Tensa / En Conflicto',
    sub: 'Desacuerdo grave, reclamo o sobrecosto',
    color: 'border-rose-500 bg-rose-50 text-rose-900 ring-2 ring-rose-200 shadow-xs font-bold',
    idle: 'border-gray-200 hover:border-rose-300 text-gray-700 bg-white',
    dot: 'bg-rose-500',
  },
];

export const PostReunionCierreModal: React.FC<PostReunionCierreModalProps> = ({
  isOpen,
  onClose,
  reunion,
  isManagerOrHR = false,
  onSaved,
  onIrASnapshot,
}) => {
  const [resultado, setResultado] = useState('');
  const [compromisos, setCompromisos] = useState('');
  const [acta, setActa] = useState('');
  const [archivoTranscripcion, setArchivoTranscripcion] = useState<File | null>(null);
  const [proveedorIA, setProveedorIA] = useState('AUTO');
  const [analizandoIA, setAnalizandoIA] = useState(false);
  const [diagnosticoData, setDiagnosticoData] = useState<DiagnosticoReunion | null>(null);
  const [diagnosticoModalOpen, setDiagnosticoModalOpen] = useState(false);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen && reunion) {
      setResultado(reunion.resultado || '');
      setCompromisos(reunion.compromisos || '');
      setActa(reunion.acta || '');
      setArchivoTranscripcion(null);
      setError(null);
    }
  }, [isOpen, reunion]);

  if (!isOpen || !reunion) return null;

  const handleAnalizarConIA = async () => {
    if (!archivoTranscripcion && !acta.trim()) {
      setError('Cargue un archivo de transcripción (.pdf, .docx, .txt) o escriba el acta para analizar con IA.');
      return;
    }
    try {
      setError(null);
      setAnalizandoIA(true);
      const res = await reunionesApi.analizarTranscripcion(archivoTranscripcion, acta, proveedorIA);
      if (res && res.diagnostico) {
        setDiagnosticoData(res.diagnostico);
        setDiagnosticoModalOpen(true);
      }
    } catch (err: any) {
      setError(err?.response?.data?.error || 'Error al analizar la transcripción con IA.');
    } finally {
      setAnalizandoIA(false);
    }
  };

  const handleGuardar = async (abrirSnapshotDespues: boolean) => {
    try {
      setError(null);
      setGuardando(true);
      await reunionesApi.patch(reunion.id, {
        resultado,
        compromisos,
        acta,
      });
      invalidateAppCaches(['reuniones', 'calendario', 'proyectos']);
      onSaved?.();
      onClose();
      if (abrirSnapshotDespues && onIrASnapshot) {
        onIrASnapshot(reunion);
      }
    } catch (err: any) {
      setError(
        err?.response?.data?.detail ||
          err?.response?.data?.error ||
          'No se pudo guardar el cierre de la reunión.'
      );
    } finally {
      setGuardando(false);
    }
  };

  return (
    <>
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-xs p-4 overflow-y-auto">
        <div className="bg-white rounded-2xl shadow-2xl w-full max-w-3xl max-h-[92vh] flex flex-col overflow-hidden border border-gray-100">
          {/* Header */}
          <div className="px-6 py-4 border-b border-gray-100 flex items-center justify-between bg-gradient-to-r from-emerald-800 via-teal-800 to-indigo-900 text-white">
            <div className="flex items-center gap-3 min-w-0">
              <div className="p-2 bg-white/10 rounded-xl">
                <CheckCircle2 className="w-5 h-5 text-emerald-200" />
              </div>
              <div className="min-w-0">
                <h2 className="text-lg font-bold truncate">
                  Reunión Finalizada: ¿Cómo salió?
                </h2>
                <p className="text-xs text-emerald-100 truncate">
                  {reunion.titulo}
                  {reunion.proyectoNombre ? ` • ${reunion.proyectoNombre}` : ''}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 text-emerald-100 hover:text-white rounded-lg hover:bg-white/10 transition-colors cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Body */}
          <div className="flex-1 overflow-y-auto p-6 space-y-6">
            {error && (
              <div className="p-3 bg-rose-50 border border-rose-200 text-rose-800 rounded-xl text-xs font-medium">
                {error}
              </div>
            )}

            {/* 1. Evaluación manual */}
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-bold text-gray-800">
                    ¿Cómo fue la reunión? (Evaluación del Resultado)
                  </h3>
                  <p className="text-xs text-gray-500">
                    Selecciona el clima general y registra acuerdos o compromisos clave.
                  </p>
                </div>
                {resultado && (
                  <button
                    type="button"
                    onClick={() => setResultado('')}
                    className="text-xs text-gray-500 hover:text-gray-700 cursor-pointer"
                  >
                    ✕ Desmarcar
                  </button>
                )}
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                {OPCIONES_RESULTADO.map(item => {
                  const selected = resultado === item.id;
                  return (
                    <button
                      type="button"
                      key={item.id}
                      onClick={() => setResultado(selected ? '' : item.id)}
                      className={`p-3 rounded-xl border text-left transition-all cursor-pointer flex flex-col justify-between ${
                        selected ? item.color : item.idle
                      }`}
                    >
                      <div className="flex items-center gap-2 mb-1">
                        <span className={`w-2.5 h-2.5 rounded-full ${item.dot}`} />
                        <span className="text-xs">{item.label}</span>
                      </div>
                      <span className="text-[11px] opacity-80 leading-tight">{item.sub}</span>
                    </button>
                  );
                })}
              </div>

              <div>
                <label className="block text-xs font-semibold text-gray-700 mb-1">
                  Compromisos y acuerdos clave alcanzados (Opcional)
                </label>
                <textarea
                  value={compromisos}
                  onChange={e => setCompromisos(e.target.value)}
                  placeholder="Ej: Entregar prototipo antes del viernes 18:00hs. Cliente valida alcance el lunes..."
                  rows={2}
                  className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                />
              </div>
            </div>

            {/* 2. Acta de Reunión y Transcripción */}
            <div className="p-4 bg-gray-50 border border-gray-200 rounded-2xl space-y-3">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-gray-800 flex items-center gap-2">
                    <span>Acta de Reunión y Transcripción</span>
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-indigo-100 text-indigo-700">
                      ✨ Opcional con IA
                    </span>
                  </h3>
                  <p className="text-xs text-gray-500">
                    Escribe conclusiones o sube una transcripción (.pdf, .docx, .txt) para resumir automáticamente.
                  </p>
                </div>

                <div className="flex items-center gap-2 flex-wrap">
                  <select
                    value={proveedorIA}
                    onChange={e => setProveedorIA(e.target.value)}
                    className="px-2.5 py-1.5 text-xs border border-indigo-200 rounded-xl bg-white text-indigo-950 font-semibold cursor-pointer"
                  >
                    <option value="AUTO">✨ Auto (Predeterminado)</option>
                    <option value="GEMINI">Google Gemini</option>
                    <option value="GROK">xAI Grok</option>
                    <option value="CLAUDE">Anthropic Claude</option>
                    <option value="OPENAI">OpenAI (GPT)</option>
                    <option value="LOCAL">Motor Local (Offline)</option>
                  </select>

                  <button
                    type="button"
                    onClick={handleAnalizarConIA}
                    disabled={analizandoIA}
                    className="px-3 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
                  >
                    <Sparkles className="w-3.5 h-3.5" />
                    <span>{analizandoIA ? 'Analizando...' : 'Analizar con IA'}</span>
                  </button>
                </div>
              </div>

              <div className="flex items-center gap-3 p-3 bg-white border border-indigo-100 rounded-xl">
                <Upload className="w-4 h-4 text-indigo-600 shrink-0" />
                <div className="flex-1 text-xs truncate">
                  <span className="font-semibold text-gray-800">
                    {archivoTranscripcion ? archivoTranscripcion.name : 'Subir archivo de transcripción (.pdf, .docx, .txt):'}
                  </span>
                </div>
                <label className="px-3 py-1 bg-indigo-50 border border-indigo-200 text-indigo-700 hover:bg-indigo-100 rounded-lg text-xs font-semibold cursor-pointer">
                  <input
                    type="file"
                    accept=".pdf,.docx,.txt"
                    className="hidden"
                    onChange={e => setArchivoTranscripcion(e.target.files?.[0] || null)}
                  />
                  {archivoTranscripcion ? 'Cambiar' : 'Elegir archivo'}
                </label>
                {archivoTranscripcion && (
                  <button
                    type="button"
                    onClick={() => setArchivoTranscripcion(null)}
                    className="text-xs text-rose-500 hover:text-rose-700 cursor-pointer"
                  >
                    ✕
                  </button>
                )}
              </div>

              <textarea
                value={acta}
                onChange={e => setActa(e.target.value)}
                placeholder="Resumen, temas tratados o transcripción de la reunión..."
                rows={4}
                className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm bg-white focus:ring-2 focus:ring-indigo-500 focus:outline-none"
              />
            </div>
          </div>

          {/* Footer */}
          <div className="px-6 py-4 border-t border-gray-100 bg-gray-50 flex flex-wrap items-center justify-between gap-2">
            <button
              type="button"
              onClick={onClose}
              disabled={guardando}
              className="px-4 py-2 text-xs font-semibold text-gray-600 hover:bg-gray-200/70 rounded-xl transition-colors cursor-pointer"
            >
              Omitir por ahora
            </button>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => handleGuardar(false)}
                disabled={guardando}
                className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-semibold flex items-center gap-1.5 shadow-sm disabled:opacity-50 cursor-pointer"
              >
                <Save className="w-4 h-4" />
                <span>{guardando ? 'Guardando...' : 'Guardar Cierre'}</span>
              </button>
              {isManagerOrHR && reunion.proyectoId && onIrASnapshot && (
                <button
                  type="button"
                  onClick={() => handleGuardar(true)}
                  disabled={guardando}
                  className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-xs font-semibold flex items-center gap-1.5 shadow-sm disabled:opacity-50 cursor-pointer"
                >
                  <Activity className="w-4 h-4" />
                  <span>Guardar y Actualizar Salud</span>
                </button>
              )}
            </div>
          </div>
        </div>
      </div>

      <DiagnosticoReunionModal
        isOpen={diagnosticoModalOpen}
        onClose={() => setDiagnosticoModalOpen(false)}
        diagnostico={diagnosticoData}
        tituloReunion={reunion.titulo}
        onAplicarResumen={resumen => {
          setActa(resumen);
          if (diagnosticoData?.calificacion) setResultado(diagnosticoData.calificacion);
          if (diagnosticoData?.compromisos?.length) {
            setCompromisos(diagnosticoData.compromisos.join('\n'));
          }
        }}
      />
    </>
  );
};

export default PostReunionCierreModal;
