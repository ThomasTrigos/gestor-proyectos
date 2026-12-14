import React, { useState, useEffect } from 'react';
import { Calendar, Save, X, AlertCircle } from 'lucide-react';
import { tareasApi } from '../../api/tareas';
import { invalidateAppCaches } from '../../api/queryClient';
import { Tarea } from '../../types';

interface EditarFechaTareaModalProps {
  isOpen: boolean;
  onClose: () => void;
  tarea: Tarea | null;
  onSaved?: () => void;
}

export const EditarFechaTareaModal: React.FC<EditarFechaTareaModalProps> = ({
  isOpen,
  onClose,
  tarea,
  onSaved,
}) => {
  const [fechaInicio, setFechaInicio] = useState('');
  const [fechaLimite, setFechaLimite] = useState('');
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen && tarea) {
      setFechaInicio(tarea.fecha_inicio ? String(tarea.fecha_inicio).split('T')[0] : '');
      setFechaLimite(tarea.fecha_limite ? String(tarea.fecha_limite).split('T')[0] : '');
      setError(null);
    }
  }, [isOpen, tarea]);

  if (!isOpen || !tarea) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!fechaLimite) {
      setError('La fecha límite es obligatoria.');
      return;
    }
    if (fechaInicio && fechaInicio > fechaLimite) {
      setError('La fecha de comienzo no puede ser posterior a la fecha límite.');
      return;
    }

    try {
      setError(null);
      setGuardando(true);
      await tareasApi.patch(tarea.id, {
        fecha_inicio: fechaInicio || null,
        fecha_limite: fechaLimite,
      } as any);
      invalidateAppCaches(['tareas', 'calendario', 'proyectos']);
      onSaved?.();
      onClose();
    } catch (err: any) {
      setError(
        err?.response?.data?.detail ||
          err?.response?.data?.error ||
          'No se pudo actualizar las fechas de la tarea.'
      );
    } finally {
      setGuardando(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-xs p-4"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-2xl shadow-2xl w-full max-w-md overflow-hidden border border-gray-200"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-5 py-4 border-b border-gray-100 flex items-center justify-between bg-gray-50">
          <div className="flex items-center gap-2 min-w-0">
            <div className="p-2 bg-amber-100 text-amber-700 rounded-xl shrink-0">
              <Calendar className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <h3 className="text-sm font-bold text-gray-900 truncate">Editar Fechas de Tarea</h3>
              <p className="text-xs text-gray-500 truncate">{tarea.titulo}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 text-gray-400 hover:text-gray-600 rounded-lg cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          {error && (
            <div className="p-3 bg-rose-50 border border-rose-200 text-rose-800 rounded-xl text-xs flex items-start gap-2">
              <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-gray-700 mb-1">
              Fecha de Comienzo <span className="text-gray-400 font-normal">(Opcional)</span>
            </label>
            <input
              type="date"
              value={fechaInicio}
              onChange={(e) => setFechaInicio(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-gray-700 mb-1">
              Fecha Límite / Terminación <span className="text-red-500">*</span>
            </label>
            <input
              type="date"
              required
              value={fechaLimite}
              onChange={(e) => setFechaLimite(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-gray-100">
            <button
              type="button"
              onClick={onClose}
              disabled={guardando}
              className="px-4 py-2 text-xs font-semibold text-gray-600 bg-white border border-gray-300 rounded-xl hover:bg-gray-50 cursor-pointer"
            >
              Cancelar
            </button>
            <button
              type="submit"
              disabled={guardando}
              className="px-4 py-2 text-xs font-semibold text-white bg-indigo-600 hover:bg-indigo-700 rounded-xl flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
            >
              <Save className="w-3.5 h-3.5" />
              <span>{guardando ? 'Guardando...' : 'Guardar Fechas'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

export default EditarFechaTareaModal;
