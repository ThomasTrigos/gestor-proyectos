import React, { useEffect, useState } from 'react';
import { getCargaTrabajo, CargaTrabajo } from '../../api/metricas';
import { tareasApi } from '../../api/tareas';
import { queryClient } from '../../api/queryClient';
import { Tarea } from '../../types';
import { TareasGrupoModal } from '../tareas/TareasGrupoModal';
import Card from '../ui/Card';
import LoadingSpinner from '../ui/LoadingSpinner';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';

interface CargaTrabajoWidgetProps {
  data?: CargaTrabajo[];
  loading?: boolean;
}

const CargaTrabajoWidget: React.FC<CargaTrabajoWidgetProps> = ({
  data: externalData,
  loading: externalLoading,
}) => {
  const isControlled = externalData !== undefined || externalLoading !== undefined;
  const [internalData, setInternalData] = useState<CargaTrabajo[]>([]);
  const [internalLoading, setInternalLoading] = useState(!isControlled);
  const [grupoModal, setGrupoModal] = useState<{
    titulo: string;
    subtitulo: string;
    tareas: Tarea[];
  } | null>(null);

  useEffect(() => {
    if (isControlled) return;
    getCargaTrabajo().then(setInternalData).finally(() => setInternalLoading(false));
  }, [isControlled]);

  const data = isControlled ? (externalData ?? []) : internalData;
  const loading = isControlled ? Boolean(externalLoading) && externalData === undefined : internalLoading;

  if (loading) return <Card className="flex justify-center p-8 h-80"><LoadingSpinner /></Card>;

  const hoyStr = new Date().toISOString().split('T')[0];

  const chartData = data.map(d => ({
    personalId: String(d.personal_id || (d as any).id || ''),
    fullName: `${d.nombre} ${d.apellido || ''}`.trim(),
    name: d.nombre,
    'Proyectos Activos': d.proyectos_activos,
    'Tareas Pendientes': d.tareas_pendientes,
    'Tareas Vencidas': d.tareas_vencidas,
  }));

  const handleBarClick = async (entry: any, tipo: 'PENDIENTE' | 'VENCIDA' | 'TODAS', label: string) => {
    const item = entry?.payload || entry;
    if (!item?.personalId) return;

    const todas = await queryClient.fetchQuery({
      queryKey: ['tareas', 'all'],
      queryFn: () => tareasApi.getAll(),
    });
    const filtradas = (todas || []).filter((t: Tarea) => {
      const asigId = typeof t.asignado_a === 'object' ? (t.asignado_a as any)?.id : t.asignado_a;
      if (String(asigId || '') !== item.personalId) return false;
      if (tipo === 'PENDIENTE') return t.estado === 'PENDIENTE';
      if (tipo === 'VENCIDA') {
        if (t.estado !== 'PENDIENTE' || !t.fecha_limite) return false;
        return String(t.fecha_limite).split('T')[0] < hoyStr;
      }
      return true;
    });

    setGrupoModal({
      titulo: `${item.fullName} — ${label}`,
      subtitulo: 'Tareas filtradas desde el gráfico de Carga de Trabajo',
      tareas: filtradas,
    });
  };

  return (
    <Card className="p-4 h-96 flex flex-col">
      <div className="flex items-center justify-between mb-2">
        <h3 className="text-lg font-semibold">Carga de Trabajo</h3>
        <span className="text-[11px] text-gray-400">Clic en una barra para ver tareas</span>
      </div>
      <div className="flex-1">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={chartData} margin={{ top: 20, right: 30, left: 20, bottom: 5 }} layout="vertical">
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis type="number" />
            <YAxis dataKey="name" type="category" width={80} />
            <Tooltip />
            <Legend />
            <Bar dataKey="Proyectos Activos" fill="#8b5cf6" cursor="pointer" onClick={(e) => handleBarClick(e, 'TODAS', 'Todas las Tareas')} />
            <Bar dataKey="Tareas Pendientes" fill="#3b82f6" cursor="pointer" onClick={(e) => handleBarClick(e, 'PENDIENTE', 'Tareas Pendientes')} />
            <Bar dataKey="Tareas Vencidas" fill="#ef4444" cursor="pointer" onClick={(e) => handleBarClick(e, 'VENCIDA', 'Tareas Vencidas')} />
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

export default CargaTrabajoWidget;
