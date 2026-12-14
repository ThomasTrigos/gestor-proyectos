import { useQuery } from '@tanstack/react-query';
import { getTableroCompleto } from '../../api/metricas';
import { useAuth } from '../../hooks/useAuth';
import ResumenGeneralWidget from '../../components/dashboard/ResumenGeneralWidget';
import ProyectosPorEstadoWidget from '../../components/dashboard/ProyectosPorEstadoWidget';
import TareasPorProgramadorWidget from '../../components/dashboard/TareasPorProgramadorWidget';
import ResumenFinancieroWidget from '../../components/dashboard/ResumenFinancieroWidget';
import ProximasReunionesWidget from '../../components/dashboard/ProximasReunionesWidget';
import CargaTrabajoWidget from '../../components/dashboard/CargaTrabajoWidget';
import ProyectosPorVencerWidget from '../../components/dashboard/ProyectosPorVencerWidget';

export default function DashboardPage() {
  const { user } = useAuth();
  const { data: tablero, isLoading } = useQuery({
    queryKey: ['tablero-completo', user?.id],
    queryFn: getTableroCompleto,
  });

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-gray-900">Tablero de Control</h1>
      
      {/* 1. Resumen General */}
      <ResumenGeneralWidget data={tablero?.resumen_general} loading={isLoading} />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* 2. Proyectos por Estado */}
        <ProyectosPorEstadoWidget data={tablero?.proyectos_por_estado} loading={isLoading} />
        
        {/* 3. Tareas por Programador */}
        <TareasPorProgramadorWidget data={tablero?.tareas_por_programador} loading={isLoading} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* 4. Resumen Financiero */}
        <ResumenFinancieroWidget data={tablero?.resumen_financiero} loading={isLoading} />

        {/* 5. Próximas Reuniones */}
        <ProximasReunionesWidget data={tablero?.proximas_reuniones} loading={isLoading} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* 6. Carga de Trabajo */}
        <CargaTrabajoWidget data={tablero?.carga_trabajo} loading={isLoading} />

        {/* 7. Proyectos por Vencer */}
        <ProyectosPorVencerWidget data={tablero?.proyectos_por_vencer} loading={isLoading} />
      </div>
    </div>
  );
}
