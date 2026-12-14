import React, { useEffect, useState } from 'react';
import { getTareasPorProgramador, TareaPorProgramador } from '../../api/metricas';
import { tareasApi } from '../../api/tareas';
import { queryClient } from '../../api/queryClient';
import { Tarea } from '../../types';
import { TareasGrupoModal } from '../tareas/TareasGrupoModal';
import Card from '../ui/Card';
import LoadingSpinner from '../ui/LoadingSpinner';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';

interface TareasPorProgramadorWidgetProps {
  data?: TareaPorProgramador[];
  loading?: boolean;
}

const TareasPorProgramadorWidget: React.FC<TareasPorProgramadorWidgetProps> = ({
  data: externalData,
  loading: externalLoading,
}) => {
  const isControlled = externalData !== undefined || externalLoading !== undefined;
  const [internalData, setInternalData] = useState<TareaPorProgramador[]>([]);
  const [internalLoading, setInternalLoading] = useState(!isControlled);
  const [grupoModal, setGrupoModal] = useState<{
    titulo: string;
    subtitulo: string;
    tareas: Tarea[];
  } | null>(null);

  useEffect(() => {
    if (isControlled) return;
    getTareasPorProgramador().then(setInternalData).finally(() => setInternalLoading(false));
  }, [isControlled]);

  const data = isControlled ? (externalData ?? []) : internalData;
  const loading = isControlled ? Boolean(externalLoading) && externalData === undefined : internalLoading;

  if (loading) return <Card className="flex justify-center p-8 h-80"><LoadingSpinner /></Card>;

  const hoyStr = new Date().toISOString().split('T')[0];

  const chartData = data.map(d => ({
    personalId: String(d.personal_id || (d as any).id || ''),
    fullName: `${d.nombre} ${d.apellido || ''}`.trim(),
    name: `${d.nombre} ${d.apellido ? d.apellido[0] + '.' : ''}`,
    Pendientes: d.pendientes,
    'En Progreso': d.en_progreso,
    Completadas: d.completadas
  }));

  const handleBarClick = async (entry: any, estadoFiltro: 'PENDIENTE' | 'EN_PROGRESO' | 'COMPLETADA', labelEstado: string) => {
    const item = entry?.payload || entry;
    if (!item?.personalId) return;

    const todas = await queryClient.fetchQuery({
      queryKey: ['tareas', 'all'],
      queryFn: () => tareasApi.getAll(),
    });
    const filtradas = (todas || []).filter((t: Tarea) => {
      const asigId = typeof t.asignado_a === 'object' ? (t.asignado_a as any)?.id : t.asignado_a;
      return String(asigId || '') === item.personalId && t.estado === estadoFiltro;
    });

    setGrupoModal({
      titulo: `${item.fullName} — ${labelEstado}`,
      subtitulo: 'Tareas filtradas desde el gráfico de Tareas por Programador',
      tareas: filtradas,
    });
  };

  return (
    <Card className="p-4 h-96 flex flex-col">
      <div className="flex items-center justify-between mb-2">
        <h3 className="text-lg font-semibold">Tareas por Programador</h3>
        <span className="text-[11px] text-gray-400">Clic en una barra para ver tareas</span>
      </div>
      <div className="flex-1">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={chartData} margin={{ top: 20, right: 30, left: 20, bottom: 5 }}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="name" />
            <YAxis />
            <Tooltip />
            <Legend />
            <Bar dataKey="Pendientes" stackId="a" fill="#94a3b8" cursor="pointer" onClick={(e) => handleBarClick(e, 'PENDIENTE', 'Pendientes')} />
            <Bar dataKey="En Progreso" stackId="a" fill="#3b82f6" cursor="pointer" onClick={(e) => handleBarClick(e, 'EN_PROGRESO', 'En Progreso')} />
            <Bar dataKey="Completadas" stackId="a" fill="#22c55e" cursor="pointer" onClick={(e) => handleBarClick(e, 'COMPLETADA', 'Completadas')} />
          </BarChart>
        </ResponsiveContainer>
      </div>

      <TareasGrupoModal
        isOpen={!!grupoModal}
        onClose={() => setGrupoModal(null)}
        titulo={grupoModal?.titulo || 'Tareas Agrupadas'}
        subtitulo={grupoModal?.subtitulo}
        tareas={grupoModal?.tareas || []}
        hoyStr={hoyStr}
      />
    </Card>
  );
};

export default TareasPorProgramadorWidget;
