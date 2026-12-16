import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { X, Calendar, Edit3, ExternalLink, Layers, Info } from 'lucide-react';
import {
  Tarea,
  ESTADO_TAREA_LABELS,
  PRIORIDAD_LABELS,
  ESTADO_PROYECTO_LABELS,
  EstadoProyectoEnum,
} from '../../types';
import Badge from '../ui/Badge';
import { formatDate } from '../../utils/formatters';
import { getEstadoPlazo, ESTADO_PLAZO_CONFIG } from './TableroTareas';

interface TareasGrupoModalProps {
  isOpen: boolean;
  onClose: () => void;
  titulo: string;
  subtitulo?: string;
  tareas: Tarea[];
  hoyStr: string;
  onEditarFecha?: (tarea: Tarea) => void;
}

const getPrioridadVariant = (prioridad: string) => {
  switch (prioridad) {
    case 'BAJA': return 'green';
    case 'MEDIA': return 'yellow';
    case 'ALTA': return 'orange';
    case 'URGENTE': return 'red';
    default: return 'gray';
  }
};

const getEstadoVariant = (estado: string) => {
  switch (estado) {
    case 'COMPLETADA': return 'success';
    case 'EN_PROGRESO': return 'blue';
    case 'PENDIENTE': return 'warning';
    case 'CANCELADA': return 'danger';
    default: return 'gray';
  }
};

export const TareasGrupoModal: React.FC<TareasGrupoModalProps> = ({
  isOpen,
  onClose,
  titulo,
  subtitulo,
  tareas,
  hoyStr,
  onEditarFecha,
}) => {
  const [selectedId, setSelectedId] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) {
      setSelectedId(null);
    } else if (tareas.length === 1) {
      setSelectedId(tareas[0].id);
    } else {
      setSelectedId(null);
    }
  }, [isOpen, tareas]);

  if (!isOpen) return null;

  const selectedTarea = tareas.find((t) => t.id === selectedId) || null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-xs p-4 overflow-y-auto"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-2xl shadow-2xl w-full max-w-5xl max-h-[88vh] flex flex-col overflow-hidden border border-gray-200"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between bg-gradient-to-r from-indigo-900 via-indigo-800 to-blue-900 text-white">
          <div className="flex items-center gap-3 min-w-0">
            <div className="p-2 bg-white/10 rounded-xl shrink-0">
              <Layers className="w-5 h-5 text-indigo-200" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-base sm:text-lg font-bold truncate">{titulo}</h2>
                <span className="px-2.5 py-0.5 rounded-full text-xs font-extrabold bg-white/20 text-white">
                  {tareas.length} {tareas.length === 1 ? 'tarea' : 'tareas'}
                </span>
              </div>
              {subtitulo && (
                <p className="text-xs text-indigo-200 truncate mt-0.5">{subtitulo}</p>
              )}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 text-indigo-200 hover:text-white rounded-lg hover:bg-white/10 transition-colors cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Table Content */}
        <div className="flex-1 overflow-auto p-4 sm:p-6 space-y-4">
          {tareas.length === 0 ? (
            <div className="py-12 text-center text-sm text-gray-500 italic">
              No se encontraron tareas en este grupo para los filtros actuales.
            </div>
          ) : (
            <>
              <div className="border border-gray-200 rounded-xl overflow-x-auto max-h-64 overflow-y-auto">
                <table className="min-w-full divide-y divide-gray-200 text-sm">
                  <thead className="bg-gray-50">
                    <tr>
                      <th className="px-4 py-3 text-left text-xs font-bold text-gray-600 uppercase tracking-wider">Tarea</th>
                      <th className="px-4 py-3 text-left text-xs font-bold text-gray-600 uppercase tracking-wider">Proyecto</th>
                      <th className="px-4 py-3 text-left text-xs font-bold text-gray-600 uppercase tracking-wider">Responsable</th>
                      <th className="px-4 py-3 text-left text-xs font-bold text-gray-600 uppercase tracking-wider">Prioridad</th>
                      <th className="px-4 py-3 text-left text-xs font-bold text-gray-600 uppercase tracking-wider">Estado</th>
                      <th className="px-4 py-3 text-left text-xs font-bold text-gray-600 uppercase tracking-wider">Comienzo</th>
                      <th className="px-4 py-3 text-left text-xs font-bold text-gray-600 uppercase tracking-wider">Límite</th>
                      <th className="px-4 py-3 text-left text-xs font-bold text-gray-600 uppercase tracking-wider">Cumplimiento</th>
                      <th className="px-4 py-3 text-right text-xs font-bold text-gray-600 uppercase tracking-wider">Acciones</th>
                    </tr>
                  </thead>
                  <tbody className="bg-white divide-y divide-gray-100">
                    {tareas.map((t) => {
                      const plazo = getEstadoPlazo(t, hoyStr);
                      const plazoConf = ESTADO_PLAZO_CONFIG[plazo];
                      const proyectoId = t.proyecto_id || (typeof t.proyecto === 'object' ? (t.proyecto as any)?.id : t.proyecto);
                      const isSel = selectedId === t.id;

                      return (
                        <tr
                          key={t.id}
                          onClick={() => setSelectedId(t.id)}
                          className={`cursor-pointer transition-colors ${isSel ? 'bg-indigo-50/90 ring-1 ring-inset ring-indigo-300' : 'hover:bg-gray-50/80'}`}
                        >
                          <td className="px-4 py-3 max-w-xs">
                            <div className="font-semibold text-gray-900">{t.titulo}</div>
                            {t.descripcion && (
                              <div className="text-xs text-gray-500 truncate max-w-xs">{t.descripcion}</div>
                            )}
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap text-xs font-medium text-gray-800">
                            {t.proyecto_nombre || (typeof t.proyecto === 'object' ? (t.proyecto as any)?.nombre : '-') || '-'}
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap text-xs text-gray-700">
                            {t.asignado_a_nombre || (t.asignado_a ? `${t.asignado_a.nombre} ${t.asignado_a.apellido}` : 'Sin asignar')}
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap">
                            <Badge variant={getPrioridadVariant(t.prioridad)}>
                              {PRIORIDAD_LABELS[t.prioridad] || t.prioridad}
                            </Badge>
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap">
                            <Badge variant={getEstadoVariant(t.estado)}>
                              {ESTADO_TAREA_LABELS[t.estado] || t.estado}
                            </Badge>
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap text-xs text-gray-600">
                            {t.fecha_inicio ? formatDate(t.fecha_inicio) : <span className="text-gray-400 italic">-</span>}
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap text-xs font-medium text-gray-800">
                            {formatDate(t.fecha_limite)}
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap">
                            <span className={`inline-block text-[11px] font-semibold px-2 py-0.5 rounded-full border ${plazoConf.badgeClass}`}>
                              {plazoConf.label}
                            </span>
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap text-right" onClick={(e) => e.stopPropagation()}>
                            <div className="inline-flex items-center gap-2">
                              {onEditarFecha && (
                                <button
                                  type="button"
                                  onClick={() => onEditarFecha(t)}
                                  className="inline-flex items-center gap-1 px-2 py-1 text-xs font-semibold rounded bg-amber-50 text-amber-800 hover:bg-amber-100 border border-amber-200 cursor-pointer"
                                  title="Editar fecha de inicio / límite"
                                >
                                  <Calendar className="w-3.5 h-3.5" />
                                  <span>Fecha</span>
                                </button>
                              )}
                              <Link
                                to={`/tareas/${t.id}/editar`}
                                onClick={onClose}
                                className="inline-flex items-center gap-1 px-2 py-1 text-xs font-semibold rounded bg-indigo-50 text-indigo-700 hover:bg-indigo-100 border border-indigo-200"
                                title="Cambiar datos de la tarea"
                              >
                                <Edit3 className="w-3.5 h-3.5" />
                                <span>Datos</span>
                              </Link>
                              {proyectoId && (
                                <Link
                                  to={`/proyectos/${proyectoId}/kanban`}
                                  onClick={onClose}
                                  className="text-gray-400 hover:text-indigo-600 p-1"
                                  title="Abrir tablero Kanban del proyecto"
                                >
                                  <ExternalLink className="w-3.5 h-3.5" />
                                </Link>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* Panel de Propiedades de la Tarea Seleccionada */}
              {selectedTarea ? (
                <div className="p-4 bg-indigo-50/40 border border-indigo-200 rounded-xl space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-indigo-100 pb-2.5">
                    <div>
                      <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-600">Propiedades de la Tarea Seleccionada</span>
                      <h3 className="text-base font-bold text-gray-900">{selectedTarea.titulo}</h3>
                    </div>
                    <div className="flex items-center gap-2">
                      {onEditarFecha && (
                        <button
                          type="button"
                          onClick={() => onEditarFecha(selectedTarea)}
                          className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-amber-500 hover:bg-amber-600 text-white inline-flex items-center gap-1 cursor-pointer"
                        >
                          <Calendar className="w-3.5 h-3.5" />
                          <span>Editar Fecha</span>
                        </button>
                      )}
                      <Link
                        to={`/tareas/${selectedTarea.id}/editar`}
                        onClick={onClose}
                        className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white inline-flex items-center gap-1"
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                        <span>Cambiar Datos</span>
                      </Link>
                    </div>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
                    <div>
                      <span className="text-gray-500 block">Proyecto</span>
                      <strong className="text-gray-900">{selectedTarea.proyecto_nombre || '-'}</strong>
                    </div>
                    <div>
                      <span className="text-gray-500 block">Empresa</span>
                      <strong className="text-gray-900">{selectedTarea.empresa_nombre || '-'}</strong>
                    </div>
                    <div>
                      <span className="text-gray-500 block">Responsable</span>
                      <strong className="text-gray-900">{selectedTarea.asignado_a_nombre || 'Sin asignar'}</strong>
                      {selectedTarea.asignado_a_email && (
                        <span className="text-[11px] text-gray-500 block">{selectedTarea.asignado_a_email}</span>
                      )}
                    </div>
                    <div>
                      <span className="text-gray-500 block">Estado / Columna Kanban</span>
                      <strong className="text-gray-900">
                        {ESTADO_TAREA_LABELS[selectedTarea.estado] || selectedTarea.estado}
                        {selectedTarea.columna_kanban_nombre ? ` (${selectedTarea.columna_kanban_nombre})` : ''}
                      </strong>
                    </div>
                    <div>
                      <span className="text-gray-500 block">Prioridad</span>
                      <strong className="text-gray-900">{PRIORIDAD_LABELS[selectedTarea.prioridad] || selectedTarea.prioridad}</strong>
                    </div>
                    <div>
                      <span className="text-gray-500 block">Etapa de Proyecto</span>
                      <strong className="text-gray-900">
                        {selectedTarea.estado_proyecto
                          ? ESTADO_PROYECTO_LABELS[selectedTarea.estado_proyecto as EstadoProyectoEnum] || selectedTarea.estado_proyecto
                          : '-'}
                      </strong>
                    </div>
                    <div>
                      <span className="text-gray-500 block">Fecha de Comienzo</span>
                      <strong className="text-gray-900">{selectedTarea.fecha_inicio ? formatDate(selectedTarea.fecha_inicio) : 'No definida'}</strong>
                    </div>
                    <div>
                      <span className="text-gray-500 block">Fecha Límite</span>
                      <strong className="text-gray-900">{formatDate(selectedTarea.fecha_limite)}</strong>
                    </div>
                    {selectedTarea.fecha_completada && (
                      <div>
                        <span className="text-gray-500 block">Completada el</span>
                        <strong className="text-emerald-700">{formatDate(selectedTarea.fecha_completada)}</strong>
                      </div>
                    )}
                    {selectedTarea.descripcion && (
                      <div className="sm:col-span-2 lg:col-span-4">
                        <span className="text-gray-500 block">Descripción</span>
                        <p className="text-gray-800 whitespace-pre-line">{selectedTarea.descripcion}</p>
                      </div>
                    )}
                    {selectedTarea.notas && (
                      <div className="sm:col-span-2 lg:col-span-4">
                        <span className="text-gray-500 block">Notas</span>
                        <p className="text-gray-700">{selectedTarea.notas}</p>
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                <div className="p-3.5 bg-gray-50 border border-dashed border-gray-300 rounded-xl text-xs text-gray-500 flex items-center gap-2">
                  <Info className="w-4 h-4 text-indigo-500 shrink-0" />
                  <span>Haz clic en cualquier fila de la tabla para ver todas las propiedades de esa tarea.</span>
                </div>
              )}
            </>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3 bg-gray-50 border-t border-gray-200 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-xs font-semibold text-gray-700 bg-white border border-gray-300 rounded-xl hover:bg-gray-100 cursor-pointer"
          >
            Cerrar
          </button>
        </div>
      </div>
    </div>
  );
};

export default TareasGrupoModal;
