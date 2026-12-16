import React, { useEffect, useState } from 'react';
import { getProyectosPorVencer, ProyectoPorVencer } from '../../api/metricas';
import { proyectosApi } from '../../api/proyectos';
import { queryClient } from '../../api/queryClient';
import { Proyecto } from '../../types';
import { EntidadesGrupoModal } from '../common/EntidadesGrupoModal';
import Card from '../ui/Card';
import LoadingSpinner from '../ui/LoadingSpinner';

interface ProyectosPorVencerWidgetProps {
  data?: ProyectoPorVencer[];
  loading?: boolean;
}

const ProyectosPorVencerWidget: React.FC<ProyectosPorVencerWidgetProps> = ({
  data: externalData,
  loading: externalLoading,
}) => {
  const isControlled = externalData !== undefined || externalLoading !== undefined;
  const [internalData, setInternalData] = useState<ProyectoPorVencer[]>([]);
  const [internalLoading, setInternalLoading] = useState(!isControlled);
  const [modalProyectos, setModalProyectos] = useState<{
    items: Proyecto[];
    selectedId: string | null;
  } | null>(null);

  useEffect(() => {
    if (isControlled) return;
    getProyectosPorVencer().then(setInternalData).finally(() => setInternalLoading(false));
  }, [isControlled]);

  const data = isControlled ? (externalData ?? []) : internalData;
  const loading = isControlled ? Boolean(externalLoading) && externalData === undefined : internalLoading;

  if (loading) return <Card className="flex justify-center p-8 h-80"><LoadingSpinner /></Card>;

  const handleOpenProyectos = async (selectedId?: string) => {
    const todos = await queryClient.fetchQuery({
      queryKey: ['proyectos', 'activos'],
      queryFn: () => proyectosApi.getAll(),
    });
    const ids = new Set(data.map(p => String(p.id)));
    const filtrados = (todos || []).filter((p: Proyecto) => ids.has(String(p.id)));
    setModalProyectos({
      items: filtrados.length > 0 ? filtrados : (todos || []),
      selectedId: selectedId ? String(selectedId) : null,
    });
  };

  return (
    <Card className="p-4 h-96 flex flex-col">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold">Proyectos por Vencer</h3>
        {data.length > 0 && (
          <button
            type="button"
            onClick={() => handleOpenProyectos()}
            className="text-xs font-semibold text-indigo-600 hover:text-indigo-800 cursor-pointer"
          >
            Ver tabla
          </button>
        )}
      </div>
      <div className="flex-1 overflow-auto space-y-3">
        {data.map((p) => (
          <div
            key={p.id}
            onClick={() => handleOpenProyectos(p.id)}
            className="flex justify-between items-center p-3 border rounded hover:bg-indigo-50/70 hover:border-indigo-300 cursor-pointer transition-colors"
            title="Haz clic para ver detalles y propiedades del proyecto"
          >
            <div>
              <h4 className="font-medium text-gray-900">{p.nombre}</h4>
              <p className="text-xs text-gray-500">{p.empresa_nombre}</p>
            </div>
            <div className="text-right">
              <span className={`px-2 py-1 rounded text-xs font-bold ${p.dias_restantes < 0 ? 'bg-red-100 text-red-800' : p.dias_restantes <= 7 ? 'bg-orange-100 text-orange-800' : 'bg-yellow-100 text-yellow-800'}`}>
                {p.dias_restantes < 0 ? `Vencido (${Math.abs(p.dias_restantes)}d)` : `${p.dias_restantes} días`}
              </span>
              <p className="text-xs text-gray-500 mt-1">{new Date(p.fecha_estimada_fin).toLocaleDateString('es-ES')}</p>
            </div>
          </div>
        ))}
        {data.length === 0 && (
          <p className="text-center text-gray-500 mt-4">No hay proyectos cercanos a vencer</p>
        )}
      </div>

      <EntidadesGrupoModal
        isOpen={!!modalProyectos}
        onClose={() => setModalProyectos(null)}
        tipo="proyecto"
        titulo="Proyectos por Vencer"
        subtitulo="Selecciona un proyecto para ver todas sus propiedades"
        items={modalProyectos?.items || []}
        initialSelectedId={modalProyectos?.selectedId || null}
      />
    </Card>
  );
};

export default ProyectosPorVencerWidget;
