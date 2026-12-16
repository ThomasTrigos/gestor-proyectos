import React, { useEffect, useState } from 'react';
import { getResumenGeneral, ResumenGeneral } from '../../api/metricas';
import { proyectosApi } from '../../api/proyectos';
import { empresasApi } from '../../api/empresas';
import { tareasApi } from '../../api/tareas';
import { queryClient } from '../../api/queryClient';
import { Empresa, Proyecto, Tarea, EstadoProyectoEnum } from '../../types';
import { EntidadesGrupoModal, TipoEntidadModal } from '../common/EntidadesGrupoModal';
import { TareasGrupoModal } from '../tareas/TareasGrupoModal';
import Card from '../ui/Card';
import LoadingSpinner from '../ui/LoadingSpinner';

interface ResumenGeneralWidgetProps {
  data?: ResumenGeneral | null;
  loading?: boolean;
}

const ResumenGeneralWidget: React.FC<ResumenGeneralWidgetProps> = ({
  data: externalData,
  loading: externalLoading,
}) => {
  const isControlled = externalData !== undefined || externalLoading !== undefined;
  const [internalData, setInternalData] = useState<ResumenGeneral | null>(null);
  const [internalLoading, setInternalLoading] = useState(!isControlled);
  const [entidadModal, setEntidadModal] = useState<{
    tipo: TipoEntidadModal;
    titulo: string;
    items: any[];
  } | null>(null);
  const [tareasModal, setTareasModal] = useState<{
    titulo: string;
    tareas: Tarea[];
  } | null>(null);

  useEffect(() => {
    if (isControlled) return;
    getResumenGeneral().then(setInternalData).finally(() => setInternalLoading(false));
  }, [isControlled]);

  const data = isControlled ? (externalData ?? null) : internalData;
  const loading = isControlled ? Boolean(externalLoading) && externalData === undefined : internalLoading;

  if (loading) return <Card className="flex justify-center p-8"><LoadingSpinner /></Card>;
  if (!data) return null;

  const hoyStr = new Date().toISOString().split('T')[0];

  const handleVerProyectos = async (soloTrabajando: boolean) => {
    const todos: Proyecto[] = await queryClient.fetchQuery({
      queryKey: ['proyectos', 'activos'],
      queryFn: () => proyectosApi.getAll(),
    });
    const filtrados = soloTrabajando
      ? (todos || []).filter(p => (p.estado_actual?.estado || EstadoProyectoEnum.OPORTUNIDAD) === EstadoProyectoEnum.TRABAJANDO)
      : (todos || []);
    setEntidadModal({
      tipo: 'proyecto',
      titulo: soloTrabajando ? 'Proyectos Activos (Trabajando)' : 'Todos los Proyectos',
      items: filtrados,
    });
  };

  const handleVerEmpresas = async () => {
    const todas: Empresa[] = await queryClient.fetchQuery({
      queryKey: ['empresas', 'activas'],
      queryFn: () => empresasApi.getAll(),
    });
    setEntidadModal({
      tipo: 'empresa',
      titulo: 'Empresas Registradas',
      items: todas || [],
    });
  };

  const handleVerTareasPendientes = async () => {
    const todas: Tarea[] = await queryClient.fetchQuery({
      queryKey: ['tareas', 'all'],
      queryFn: () => tareasApi.getAll(),
    });
    const filtradas = (todas || []).filter(t => t.estado === 'PENDIENTE');
    setTareasModal({
      titulo: 'Tareas Pendientes',
      tareas: filtradas,
    });
  };

  return (
    <>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div
          onClick={() => handleVerProyectos(false)}
          className="cursor-pointer transition-transform hover:-translate-y-0.5"
          title="Haz clic para ver la tabla de proyectos"
        >
          <Card className="p-4 text-center hover:border-indigo-300 hover:shadow-md transition-all">
            <h3 className="text-sm font-medium text-gray-500">Total Proyectos</h3>
            <p className="mt-2 text-3xl font-bold text-gray-900">{data.total_proyectos}</p>
            <span className="text-[11px] text-indigo-600 font-medium mt-1 block">Ver listado</span>
          </Card>
        </div>
        <div
          onClick={() => handleVerProyectos(true)}
          className="cursor-pointer transition-transform hover:-translate-y-0.5"
          title="Haz clic para ver los proyectos activos"
        >
          <Card className="p-4 text-center hover:border-indigo-300 hover:shadow-md transition-all">
            <h3 className="text-sm font-medium text-gray-500">Proyectos Activos</h3>
            <p className="mt-2 text-3xl font-bold text-primary-600">{data.proyectos_activos}</p>
            <span className="text-[11px] text-indigo-600 font-medium mt-1 block">Ver listado</span>
          </Card>
        </div>
        <div
          onClick={handleVerEmpresas}
          className="cursor-pointer transition-transform hover:-translate-y-0.5"
          title="Haz clic para ver la tabla de empresas"
        >
          <Card className="p-4 text-center hover:border-indigo-300 hover:shadow-md transition-all">
            <h3 className="text-sm font-medium text-gray-500">Total Empresas</h3>
            <p className="mt-2 text-3xl font-bold text-gray-900">{data.total_empresas}</p>
            <span className="text-[11px] text-indigo-600 font-medium mt-1 block">Ver listado</span>
          </Card>
        </div>
        <div
          onClick={handleVerTareasPendientes}
          className="cursor-pointer transition-transform hover:-translate-y-0.5"
          title="Haz clic para ver la tabla de tareas pendientes"
        >
          <Card className="p-4 text-center hover:border-amber-300 hover:shadow-md transition-all">
            <h3 className="text-sm font-medium text-gray-500">Tareas Pendientes</h3>
            <p className="mt-2 text-3xl font-bold text-yellow-600">{data.tareas_pendientes}</p>
            <span className="text-[11px] text-amber-700 font-medium mt-1 block">Ver listado</span>
          </Card>
        </div>
      </div>

      <EntidadesGrupoModal
        isOpen={!!entidadModal}
        onClose={() => setEntidadModal(null)}
        tipo={entidadModal?.tipo || 'proyecto'}
        titulo={entidadModal?.titulo || ''}
        subtitulo="Selecciona una fila para ver todas sus propiedades"
        items={entidadModal?.items || []}
      />

      <TareasGrupoModal
        isOpen={!!tareasModal}
        onClose={() => setTareasModal(null)}
        titulo={tareasModal?.titulo || 'Tareas'}
        subtitulo="Selecciona una tarea para inspeccionar todas sus propiedades"
        tareas={tareasModal?.tareas || []}
        hoyStr={hoyStr}
      />
    </>
  );
};

export default ResumenGeneralWidget;
