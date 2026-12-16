import React, { useEffect, useState } from 'react';
import { getResumenFinanciero, ResumenFinanciero } from '../../api/metricas';
import { financiacionApi } from '../../api/financiacion';
import { queryClient } from '../../api/queryClient';
import { Financiacion } from '../../types';
import { EntidadesGrupoModal } from '../common/EntidadesGrupoModal';
import Card from '../ui/Card';
import LoadingSpinner from '../ui/LoadingSpinner';

interface ResumenFinancieroWidgetProps {
  data?: ResumenFinanciero[];
  loading?: boolean;
}

const ResumenFinancieroWidget: React.FC<ResumenFinancieroWidgetProps> = ({
  data: externalData,
  loading: externalLoading,
}) => {
  const isControlled = externalData !== undefined || externalLoading !== undefined;
  const [internalData, setInternalData] = useState<ResumenFinanciero[]>([]);
  const [internalLoading, setInternalLoading] = useState(!isControlled);
  const [modalFin, setModalFin] = useState<{
    moneda: string;
    items: Financiacion[];
  } | null>(null);

  useEffect(() => {
    if (isControlled) return;
    getResumenFinanciero().then(setInternalData).finally(() => setInternalLoading(false));
  }, [isControlled]);

  const data = isControlled ? (externalData ?? []) : internalData;
  const loading = isControlled ? Boolean(externalLoading) && externalData === undefined : internalLoading;

  if (loading) return <Card className="flex justify-center p-8 h-80"><LoadingSpinner /></Card>;

  const handleRowClick = async (moneda: string) => {
    const todas = await queryClient.fetchQuery({
      queryKey: ['financiacion'],
      queryFn: () => financiacionApi.getAll(),
    });
    const filtradas = (todas || []).filter((f: Financiacion) => (f.moneda || 'ARS') === moneda);
    setModalFin({ moneda, items: filtradas });
  };

  return (
    <Card className="p-4 h-96 flex flex-col">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold">Resumen Financiero</h3>
        <span className="text-[11px] text-gray-400">Clic en una fila para ver planes</span>
      </div>
      <div className="flex-1 overflow-auto">
        <table className="min-w-full divide-y divide-gray-200">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-4 py-2 text-left text-xs font-medium text-gray-500 uppercase">Moneda</th>
              <th className="px-4 py-2 text-right text-xs font-medium text-gray-500 uppercase">Acordado</th>
              <th className="px-4 py-2 text-right text-xs font-medium text-gray-500 uppercase">Cobrado</th>
              <th className="px-4 py-2 text-right text-xs font-medium text-gray-500 uppercase">Pendiente</th>
            </tr>
          </thead>
          <tbody className="bg-white divide-y divide-gray-200">
            {data.map((row) => (
              <tr
                key={row.moneda}
                onClick={() => handleRowClick(row.moneda)}
                className="cursor-pointer hover:bg-indigo-50/70 transition-colors"
                title={`Ver financiaciones en ${row.moneda}`}
              >
                <td className="px-4 py-3 font-medium text-indigo-700">{row.moneda}</td>
                <td className="px-4 py-3 text-right text-gray-500">{row.total_acordado.toLocaleString()}</td>
                <td className="px-4 py-3 text-right text-green-600">{row.total_cobrado.toLocaleString()}</td>
                <td className="px-4 py-3 text-right text-orange-600">{row.total_pendiente.toLocaleString()}</td>
              </tr>
            ))}
            {data.length === 0 && (
              <tr>
                <td colSpan={4} className="px-4 py-3 text-center text-gray-500">Sin datos financieros</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <EntidadesGrupoModal
        isOpen={!!modalFin}
        onClose={() => setModalFin(null)}
        tipo="financiacion"
        titulo={`Planes de Financiación (${modalFin?.moneda || ''})`}
        subtitulo="Selecciona un plan para ver todas sus propiedades y acceso directo"
        items={modalFin?.items || []}
      />
    </Card>
  );
};

export default ResumenFinancieroWidget;
