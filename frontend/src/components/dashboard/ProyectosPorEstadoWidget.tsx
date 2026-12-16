import React, { useEffect, useState } from 'react';
import { getProyectosPorEstado, ProyectoPorEstado } from '../../api/metricas';
import { proyectosApi } from '../../api/proyectos';
import { queryClient } from '../../api/queryClient';
import { EntidadesGrupoModal } from '../common/EntidadesGrupoModal';
import Card from '../ui/Card';
import LoadingSpinner from '../ui/LoadingSpinner';
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip, Legend } from 'recharts';
import { ESTADO_PROYECTO_LABELS, EstadoProyectoEnum, Proyecto } from '../../types';

// OPORTUNIDAD, TRABAJANDO, PAUSADO, SEGUIMIENTO, CONCRETADO, CAIDO
const COLORS = {
  'TRABAJANDO': '#2563eb', // blue
  'OPORTUNIDAD': '#eab308', // yellow
  'SEGUIMIENTO': '#9333ea', // purple
  'CONCRETADO': '#10b981', // emerald
  'PAUSADO': '#f97316', // orange
  'CAIDO': '#e11d48', // rose
};

interface ProyectosPorEstadoWidgetProps {
  data?: ProyectoPorEstado[];
  loading?: boolean;
}

const ProyectosPorEstadoWidget: React.FC<ProyectosPorEstadoWidgetProps> = ({
  data: externalData,
  loading: externalLoading,
}) => {
  const isControlled = externalData !== undefined || externalLoading !== undefined;
  const [internalData, setInternalData] = useState<ProyectoPorEstado[]>([]);
  const [internalLoading, setInternalLoading] = useState(!isControlled);
  const [modalGrupo, setModalGrupo] = useState<{
    titulo: string;
    subtitulo: string;
    items: Proyecto[];
  } | null>(null);

  useEffect(() => {
    if (isControlled) return;
    getProyectosPorEstado().then(setInternalData).finally(() => setInternalLoading(false));
  }, [isControlled]);

  const data = isControlled ? (externalData ?? []) : internalData;
  const loading = isControlled ? Boolean(externalLoading) && externalData === undefined : internalLoading;

  if (loading) return <Card className="flex justify-center p-8 h-80"><LoadingSpinner /></Card>;

  const chartData = data.map(d => ({
    estadoKey: d.estado,
    name: ESTADO_PROYECTO_LABELS[d.estado as EstadoProyectoEnum] || d.estado,
    value: d.cantidad,
    color: COLORS[d.estado as keyof typeof COLORS] || '#8884d8'
  }));

  const handleSliceClick = async (entry: any) => {
    const item = entry?.payload || entry;
    if (!item?.estadoKey) return;

    const proyectos = await queryClient.fetchQuery({
      queryKey: ['proyectos', 'activos'],
      queryFn: () => proyectosApi.getAll(),
    });
    const filtrados = (proyectos || []).filter((p: Proyecto) => {
      const est = p.estado_actual?.estado || EstadoProyectoEnum.OPORTUNIDAD;
      return est === item.estadoKey;
    });

    setModalGrupo({
      titulo: `Proyectos en estado: ${item.name}`,
      subtitulo: 'Haz clic en un proyecto para inspeccionar todas sus propiedades',
      items: filtrados,
    });
  };

  return (
    <Card className="p-4 h-96 flex flex-col">
      <div className="flex items-center justify-between mb-2">
        <h3 className="text-lg font-semibold">Proyectos por Estado</h3>
        <span className="text-[11px] text-gray-400">Clic en un sector para ver proyectos</span>
      </div>
      <div className="flex-1">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={chartData}
              cx="50%"
              cy="50%"
              outerRadius={100}
              dataKey="value"
              label
              cursor="pointer"
              onClick={handleSliceClick}
            >
              {chartData.map((entry, index) => (
                <Cell key={`cell-${index}`} fill={entry.color} className="cursor-pointer" />
              ))}
            </Pie>
            <Tooltip />
            <Legend />
          </PieChart>
        </ResponsiveContainer>
      </div>

      <EntidadesGrupoModal
        isOpen={!!modalGrupo}
        onClose={() => setModalGrupo(null)}
        tipo="proyecto"
        titulo={modalGrupo?.titulo || 'Proyectos'}
        subtitulo={modalGrupo?.subtitulo}
        items={modalGrupo?.items || []}
      />
    </Card>
  );
};

export default ProyectosPorEstadoWidget;
