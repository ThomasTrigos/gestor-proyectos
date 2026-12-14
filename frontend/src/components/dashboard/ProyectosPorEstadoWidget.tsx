import React, { useEffect, useState } from 'react';
import { getProyectosPorEstado, ProyectoPorEstado } from '../../api/metricas';
import Card from '../ui/Card';
import LoadingSpinner from '../ui/LoadingSpinner';
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip, Legend } from 'recharts';
import { ESTADO_PROYECTO_LABELS, EstadoProyectoEnum } from '../../types';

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

  useEffect(() => {
    if (isControlled) return;
    getProyectosPorEstado().then(setInternalData).finally(() => setInternalLoading(false));
  }, [isControlled]);

  const data = isControlled ? (externalData ?? []) : internalData;
  const loading = isControlled ? Boolean(externalLoading) && externalData === undefined : internalLoading;

  if (loading) return <Card className="flex justify-center p-8 h-80"><LoadingSpinner /></Card>;

  const chartData = data.map(d => ({
    name: ESTADO_PROYECTO_LABELS[d.estado as EstadoProyectoEnum] || d.estado,
    value: d.cantidad,
    color: COLORS[d.estado as keyof typeof COLORS] || '#8884d8'
  }));

  return (
    <Card className="p-4 h-96 flex flex-col">
      <h3 className="text-lg font-semibold mb-4">Proyectos por Estado</h3>
      <div className="flex-1">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={chartData} cx="50%" cy="50%" outerRadius={100} dataKey="value" label>
              {chartData.map((entry, index) => (
                <Cell key={`cell-${index}`} fill={entry.color} />
              ))}
            </Pie>
            <Tooltip />
            <Legend />
          </PieChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
};

export default ProyectosPorEstadoWidget;
