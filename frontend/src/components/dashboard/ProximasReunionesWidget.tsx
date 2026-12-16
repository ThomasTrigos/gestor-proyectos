import React, { useEffect, useState } from 'react';
import { getProximasReuniones, ProximaReunion } from '../../api/metricas';
import { reunionesApi } from '../../api/reuniones';
import { queryClient } from '../../api/queryClient';
import { Reunion } from '../../types';
import { EntidadesGrupoModal } from '../common/EntidadesGrupoModal';
import Card from '../ui/Card';
import LoadingSpinner from '../ui/LoadingSpinner';
import { Video, MapPin, Phone } from 'lucide-react';

interface ProximasReunionesWidgetProps {
  data?: ProximaReunion[];
  loading?: boolean;
}

const ProximasReunionesWidget: React.FC<ProximasReunionesWidgetProps> = ({
  data: externalData,
  loading: externalLoading,
}) => {
  const isControlled = externalData !== undefined || externalLoading !== undefined;
  const [internalData, setInternalData] = useState<ProximaReunion[]>([]);
  const [internalLoading, setInternalLoading] = useState(!isControlled);
  const [modalReuniones, setModalReuniones] = useState<{
    items: Reunion[];
    selectedId: string | null;
  } | null>(null);

  useEffect(() => {
    if (isControlled) return;
    getProximasReuniones().then(setInternalData).finally(() => setInternalLoading(false));
  }, [isControlled]);

  const data = isControlled ? (externalData ?? []) : internalData;
  const loading = isControlled ? Boolean(externalLoading) && externalData === undefined : internalLoading;

  if (loading) return <Card className="flex justify-center p-8 h-80"><LoadingSpinner /></Card>;

  const handleOpenReuniones = async (selectedId?: string) => {
    const todas = await queryClient.fetchQuery({
      queryKey: ['reuniones', 'activas', true],
      queryFn: () => reunionesApi.getAll(),
    });
    const idsProximas = new Set(data.map(r => String(r.id)));
    const filtradas = (todas || []).filter((r: Reunion) => idsProximas.has(String(r.id)));
    setModalReuniones({
      items: filtradas.length > 0 ? filtradas : (todas || []),
      selectedId: selectedId ? String(selectedId) : null,
    });
  };

  return (
    <Card className="p-4 h-96 flex flex-col">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold">Próximas Reuniones</h3>
        {data.length > 0 && (
          <button
            type="button"
            onClick={() => handleOpenReuniones()}
            className="text-xs font-semibold text-indigo-600 hover:text-indigo-800 cursor-pointer"
          >
            Ver tabla
          </button>
        )}
      </div>
      <div className="flex-1 overflow-auto space-y-3">
        {data.map((r) => (
          <div
            key={r.id}
            onClick={() => handleOpenReuniones(r.id)}
            className="border-l-4 border-primary-500 bg-gray-50 hover:bg-indigo-50/70 p-3 rounded-r cursor-pointer transition-colors"
            title="Haz clic para ver detalles y propiedades de la reunión"
          >
            <div className="flex justify-between items-start">
              <h4 className="font-medium text-gray-900 line-clamp-1">{r.motivo}</h4>
              <span className="text-xs font-semibold text-primary-600 whitespace-nowrap ml-2">
                {new Date(r.fecha_hora).toLocaleDateString('es-ES')}
              </span>
            </div>
            <p className="text-xs text-gray-500 mt-1">{r.proyecto_nombre} - {r.empresa_nombre}</p>
            <div className="flex items-center gap-2 mt-2 text-xs text-gray-600">
              {r.modalidad === 'VIRTUAL' ? <Video size={14} /> : r.modalidad === 'PRESENCIAL' ? <MapPin size={14} /> : <Phone size={14} />}
              <span>{r.modalidad}</span>
            </div>
          </div>
        ))}
        {data.length === 0 && (
          <p className="text-center text-gray-500 mt-4">No hay reuniones próximas</p>
        )}
      </div>

      <EntidadesGrupoModal
        isOpen={!!modalReuniones}
        onClose={() => setModalReuniones(null)}
        tipo="reunion"
        titulo="Próximas Reuniones"
        subtitulo="Selecciona una reunión para ver sus propiedades y participantes"
        items={modalReuniones?.items || []}
        initialSelectedId={modalReuniones?.selectedId || null}
      />
    </Card>
  );
};

export default ProximasReunionesWidget;
