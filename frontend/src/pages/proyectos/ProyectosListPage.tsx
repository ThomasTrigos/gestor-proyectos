import React, { useState, useMemo } from 'react';
import { Link } from 'react-router-dom';
import { useApiQuery } from '../../hooks/useApi';
import client from '../../api/client';
import { invalidateAppCaches } from '../../api/queryClient';
import { Table } from '../../components/ui/Table';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { Button } from '../../components/ui/Button';
import Input from '../../components/ui/Input';
import Select from '../../components/ui/Select';
import { TableSortControl } from '../../components/ui/TableSortControl';
import { useTableSort } from '../../hooks/useTableSort';
import {
  Proyecto, ESTADO_PROYECTO_LABELS, ESTADO_PROYECTO_COLORS,
  EstadoProyectoEnum, RolPersonal, TipoServicio, TIPO_SERVICIO_LABELS
} from '../../types';
import { useAuth } from '../../hooks/useAuth';
import { getResults, formatDate } from '../../utils/formatters';
import { Briefcase, Trash2, RotateCcw, AlertCircle, CheckCircle2, Layers, DollarSign } from 'lucide-react';
import { EntidadesGrupoModal } from '../../components/common/EntidadesGrupoModal';

const ESTADOS_PROYECTO_VISUAL = [
  {
    key: EstadoProyectoEnum.TRABAJANDO,
    label: 'Trabajando',
    barColor: 'bg-blue-600',
    pillColor: 'bg-blue-50 text-blue-800 border-blue-200 hover:bg-blue-100',
    dotColor: 'bg-blue-600',
  },
  {
    key: EstadoProyectoEnum.OPORTUNIDAD,
    label: 'Oportunidad',
    barColor: 'bg-yellow-400',
    pillColor: 'bg-yellow-50 text-yellow-800 border-yellow-300 hover:bg-yellow-100',
    dotColor: 'bg-yellow-400',
  },
  {
    key: EstadoProyectoEnum.SEGUIMIENTO,
    label: 'Seguimiento',
    barColor: 'bg-purple-600',
    pillColor: 'bg-purple-50 text-purple-800 border-purple-200 hover:bg-purple-100',
    dotColor: 'bg-purple-600',
  },
  {
    key: EstadoProyectoEnum.CONCRETADO,
    label: 'Concretado',
    barColor: 'bg-emerald-500',
    pillColor: 'bg-emerald-50 text-emerald-800 border-emerald-200 hover:bg-emerald-100',
    dotColor: 'bg-emerald-500',
  },
  {
    key: EstadoProyectoEnum.PAUSADO,
    label: 'Pausado',
    barColor: 'bg-orange-500',
    pillColor: 'bg-orange-50 text-orange-800 border-orange-200 hover:bg-orange-100',
    dotColor: 'bg-orange-500',
  },
  {
    key: EstadoProyectoEnum.CAIDO,
    label: 'Caído',
    barColor: 'bg-rose-600',
    pillColor: 'bg-rose-50 text-rose-800 border-rose-200 hover:bg-rose-100',
    dotColor: 'bg-rose-600',
  },
];

export default function ProyectosListPage() {
  const [tabActiva, setTabActiva] = useState<'activos' | 'papelera'>('activos');
  const [accionLoading, setAccionLoading] = useState<string | null>(null);
  const [mensaje, setMensaje] = useState<{ tipo: 'exito' | 'error'; texto: string } | null>(null);

  const { user } = useAuth();
  const isRRHH = user?.rol === RolPersonal.RRHH;
  const isManagerOrHR = isRRHH || user?.rol === RolPersonal.GERENTE;

  const endpoint = tabActiva === 'papelera' && isRRHH ? '/proyectos/?papelera=true' : '/proyectos/';
  const { data, isLoading, refetch } = useApiQuery<any>(['proyectos', tabActiva], endpoint);

  const [searchTerm, setSearchTerm] = useState('');
  const [filtroEstado, setFiltroEstado] = useState<string>('');
  const [modalProyectosEstado, setModalProyectosEstado] = useState<{
    titulo: string;
    items: Proyecto[];
  } | null>(null);

  const rawProyectos = getResults<Proyecto>(data);

  // Métrica: Estado de proyectos general (todos los proyectos)
  const resumenEstados = useMemo(() => {
    const total = rawProyectos.length;
    const conteo: Record<string, number> = {
      [EstadoProyectoEnum.OPORTUNIDAD]: 0,
      [EstadoProyectoEnum.TRABAJANDO]: 0,
      [EstadoProyectoEnum.PAUSADO]: 0,
      [EstadoProyectoEnum.SEGUIMIENTO]: 0,
      [EstadoProyectoEnum.CONCRETADO]: 0,
      [EstadoProyectoEnum.CAIDO]: 0,
    };

    rawProyectos.forEach(p => {
      const est = p.estado_actual?.estado || EstadoProyectoEnum.OPORTUNIDAD;
      if (conteo[est] !== undefined) conteo[est]++;
    });

    return { total, conteo };
  }, [rawProyectos]);

  const proyectosFiltrados = useMemo(() => {
    return rawProyectos.filter((p: Proyecto) => {
      const coincideNombre = p.nombre.toLowerCase().includes(searchTerm.toLowerCase()) ||
        (p.empresa_razon_social && p.empresa_razon_social.toLowerCase().includes(searchTerm.toLowerCase()));
      
      const estadoActual = p.estado_actual?.estado || EstadoProyectoEnum.OPORTUNIDAD;
      const coincideEstado = !filtroEstado || estadoActual === filtroEstado;

      return coincideNombre && coincideEstado;
    });
  }, [rawProyectos, searchTerm, filtroEstado]);

  const sortExtractors = useMemo(() => ({
    getText: (p: Proyecto) => p.nombre,
    getEstado: (p: Proyecto) => p.estado_actual?.estado || '',
    getUpdatedAt: (p: Proyecto) => p.updated_at,
    getCreatedAt: (p: Proyecto) => p.created_at || p.fecha_inicio_estimada
  }), []);

  const { sortedItems: proyectos, sortCriterion, setSortCriterion } = useTableSort<Proyecto>(
    proyectosFiltrados,
    sortExtractors,
    'created_at_desc'
  );

  const handleHeaderSort = (key: string) => {
    if (key === 'alfabetico') {
      setSortCriterion(sortCriterion === 'alfabetico_asc' ? 'alfabetico_desc' : 'alfabetico_asc');
    } else if (key === 'estado') {
      setSortCriterion(sortCriterion === 'estado_asc' ? 'estado_desc' : 'estado_asc');
    } else if (key === 'created_at') {
      setSortCriterion(sortCriterion === 'created_at_desc' ? 'created_at_asc' : 'created_at_desc');
    }
  };

  const getSortHeaderState = (key: string) => {
    if (key === 'alfabetico' && sortCriterion.startsWith('alfabetico')) {
      return { key, dir: sortCriterion.endsWith('asc') ? ('asc' as const) : ('desc' as const) };
    }
    if (key === 'estado' && sortCriterion.startsWith('estado')) {
      return { key, dir: sortCriterion.endsWith('asc') ? ('asc' as const) : ('desc' as const) };
    }
    if (key === 'created_at' && sortCriterion.startsWith('created_at')) {
      return { key, dir: sortCriterion.endsWith('asc') ? ('asc' as const) : ('desc' as const) };
    }
    return { key: undefined, dir: undefined };
  };

  const currentSortHeader = getSortHeaderState(
    sortCriterion.startsWith('alfabetico') ? 'alfabetico' :
    sortCriterion.startsWith('estado') ? 'estado' :
    sortCriterion.startsWith('created_at') ? 'created_at' : ''
  );

  const handleMoverAPapelera = async (id: string, nombre: string) => {
    if (!window.confirm(`¿Seguro que deseas enviar el proyecto "${nombre}" a la papelera? Los integrantes y tareas quedarán ocultos temporalmente.`)) {
      return;
    }
    try {
      setAccionLoading(id);
      setMensaje(null);
      await client.delete(`/proyectos/${id}/`);
      setMensaje({ tipo: 'exito', texto: `Proyecto "${nombre}" enviado a la papelera.` });
      invalidateAppCaches(['proyectos', 'calendario', 'tareas', 'reuniones']);
      refetch();
    } catch (err: any) {
      setMensaje({ tipo: 'error', texto: err.response?.data?.error || 'No se pudo mover a la papelera.' });
    } finally {
      setAccionLoading(null);
    }
  };

  const handleRestaurar = async (id: string, nombre: string) => {
    try {
      setAccionLoading(id);
      setMensaje(null);
      await client.post(`/proyectos/${id}/restaurar/`);
      setMensaje({ tipo: 'exito', texto: `Proyecto "${nombre}" restaurado exitosamente.` });
      invalidateAppCaches(['proyectos', 'calendario', 'tareas', 'reuniones']);
      refetch();
    } catch (err: any) {
      setMensaje({ tipo: 'error', texto: err.response?.data?.error || 'No se pudo restaurar.' });
    } finally {
      setAccionLoading(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Proyectos</h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Gestione el ciclo de vida de los proyectos, asignaciones y avance de desarrollo.
          </p>
        </div>
        {isRRHH && (
          <Link to={`/proyectos/nuevo`}>
            <Button variant="primary">+ Nuevo Proyecto</Button>
          </Link>
        )}
      </div>

      {mensaje && (
        <div className={`p-3.5 rounded-lg text-sm flex items-center gap-2 border ${
          mensaje.tipo === 'exito'
            ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
            : 'bg-rose-50 text-rose-800 border-rose-200'
        }`}>
          {mensaje.tipo === 'exito' ? (
            <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
          ) : (
            <AlertCircle className="w-4 h-4 text-rose-600 flex-shrink-0" />
          )}
          <span>{mensaje.texto}</span>
        </div>
      )}

      {/* Indicador Visual de Proyectos (Exclusivo RRHH y Gerencia) */}
      {isManagerOrHR && (
        <div className="bg-white p-5 rounded-xl border border-gray-200 shadow-sm flex flex-col justify-between">
          <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-2 mb-3">
            <div className="flex items-center gap-2">
              <div className="p-2 bg-indigo-50 text-indigo-600 rounded-lg">
                <Layers className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-sm font-bold text-gray-900">Estado de Proyectos General</h3>
                <p className="text-xs text-gray-500">Distribución de los {resumenEstados.total} proyectos en el sistema</p>
              </div>
            </div>
            {filtroEstado && (
              <button
                onClick={() => setFiltroEstado('')}
                className="text-xs text-indigo-600 hover:text-indigo-800 font-semibold cursor-pointer"
              >
                ✕ Limpiar filtro ({ESTADO_PROYECTO_LABELS[filtroEstado as EstadoProyectoEnum]})
              </button>
            )}
          </div>

          {/* Barra de Distribución Porcentual con 6 colores diferenciados */}
          {resumenEstados.total > 0 ? (
            <div className="space-y-3">
              <div className="h-3.5 w-full bg-gray-100 rounded-full overflow-hidden flex shadow-inner">
                {ESTADOS_PROYECTO_VISUAL.map(item => {
                  const cant = resumenEstados.conteo[item.key] || 0;
                  if (cant <= 0) return null;
                  return (
                    <button
                      type="button"
                      key={item.key}
                      onClick={() =>
                        setModalProyectosEstado({
                          titulo: `Proyectos en estado: ${item.label}`,
                          items: rawProyectos.filter(
                            p => (p.estado_actual?.estado || EstadoProyectoEnum.OPORTUNIDAD) === item.key
                          ),
                        })
                      }
                      style={{ width: `${(cant / resumenEstados.total) * 100}%` }}
                      className={`${item.barColor} h-full transition-opacity hover:opacity-85 cursor-pointer`}
                      title={`${item.label}: ${cant} proyecto(s) — Clic para ver en tabla`}
                    />
                  );
                })}
              </div>

              {/* Píldoras Interactivas por Estado */}
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 pt-1">
                {ESTADOS_PROYECTO_VISUAL.map(item => {
                  const cant = resumenEstados.conteo[item.key] || 0;
                  const pct = resumenEstados.total > 0 ? Math.round((cant / resumenEstados.total) * 100) : 0;
                  const activo = filtroEstado === item.key;
                  return (
                    <button
                      key={item.key}
                      onClick={() => setFiltroEstado(activo ? '' : item.key)}
                      className={`p-2 rounded-lg border text-left transition cursor-pointer ${
                        activo ? 'ring-2 ring-indigo-500 border-indigo-400 font-bold bg-white shadow-xs' : item.pillColor
                      }`}
                      title={`Filtrar por ${item.label}`}
                    >
                      <div className="flex items-center gap-1.5 text-xs font-semibold">
                        <span className={`w-2.5 h-2.5 rounded-full ${item.dotColor}`}></span>
                        <span className="truncate">{item.label}</span>
                      </div>
                      <div className="mt-1 flex items-baseline justify-between">
                        <span className="text-base font-bold">{cant}</span>
                        <span className="text-[10px] opacity-75">{pct}%</span>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          ) : (
            <p className="text-xs text-gray-400 py-3 italic">No hay proyectos para computar métricas.</p>
          )}
        </div>
      )}

      {/* Pestañas Activos vs Papelera */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3 border-b border-gray-200 pb-3">
        <div className="flex gap-2">
          <button
            onClick={() => setTabActiva('activos')}
            className={`px-4 py-2 text-sm font-semibold rounded-lg transition-colors flex items-center gap-2 ${
              tabActiva === 'activos'
                ? 'bg-primary-50 text-primary-700 border border-primary-200'
                : 'text-gray-600 hover:bg-gray-100'
            }`}
          >
            <Briefcase className="w-4 h-4" />
            <span>Proyectos Activos</span>
          </button>
          {isRRHH && (
            <button
              onClick={() => setTabActiva('papelera')}
              className={`px-4 py-2 text-sm font-semibold rounded-lg transition-colors flex items-center gap-2 ${
                tabActiva === 'papelera'
                  ? 'bg-rose-50 text-rose-700 border border-rose-200'
                  : 'text-gray-600 hover:bg-gray-100'
              }`}
            >
              <Trash2 className="w-4 h-4" />
              <span>Papelera de Reciclaje</span>
            </button>
          )}
        </div>

        {/* Control de Ordenamiento */}
        <TableSortControl
          value={sortCriterion}
          onChange={setSortCriterion}
          hasEstado={isManagerOrHR}
          labelAlphabetical="Nombre de Proyecto"
        />
      </div>

      {/* Filtros y Búsqueda */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 bg-white p-4 rounded-lg shadow-sm border">
        <div className={isManagerOrHR ? 'sm:col-span-2' : 'sm:col-span-3'}>
          <Input
            placeholder="Buscar por nombre de proyecto o empresa..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </div>
        {isManagerOrHR && (
          <div>
            <Select
              value={filtroEstado}
              onChange={(e) => setFiltroEstado(e.target.value)}
              options={[
                { value: '', label: 'Todos los estados' },
                ...Object.entries(ESTADO_PROYECTO_LABELS).map(([k, v]) => ({ value: k, label: v }))
              ]}
            />
          </div>
        )}
      </div>
      
      {isLoading ? (
        <LoadingSpinner />
      ) : (
        <Table
          headers={[
            { label: 'Proyecto', sortKey: 'alfabetico' },
            'Empresa',
            ...(isManagerOrHR ? [{ label: 'Estado Actual', sortKey: 'estado' }, 'Salud (PHS)'] : []),
            { label: 'Fecha Inicio / Registro', sortKey: 'created_at' },
            'Equipo',
            'Acciones'
          ]}
          currentSortKey={currentSortHeader.key}
          sortDirection={currentSortHeader.dir}
          onSort={handleHeaderSort}
        >
          {proyectos.length > 0 ? (
            proyectos.map((item: Proyecto) => {
              const estado = (item.estado_actual?.estado as EstadoProyectoEnum) || EstadoProyectoEnum.OPORTUNIDAD;
              return (
                <tr key={item.id} className="hover:bg-gray-50 transition-colors">
                  <td className="px-6 py-4 whitespace-nowrap">
                    <Link to={`/proyectos/${item.id}`} className="font-semibold text-primary-600 hover:text-primary-900">
                      {item.nombre}
                    </Link>
                    {tabActiva === 'papelera' && (
                      <span className="ml-2 inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-rose-100 text-rose-800">
                        En papelera
                      </span>
                    )}
                    <div className="text-xs text-gray-500 truncate max-w-xs">
                      {Array.isArray(item.tipo_servicio) && item.tipo_servicio.length > 0
                        ? item.tipo_servicio.map((s: string) => {
                            if (s === 'OTRO') {
                              return item.tipo_servicio_otro ? `Otro (${item.tipo_servicio_otro})` : 'Otro';
                            }
                            return TIPO_SERVICIO_LABELS[s as TipoServicio] || s;
                          }).join(', ')
                        : ''}
                    </div>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-700">
                    {item.empresa_razon_social || '-'}
                  </td>
                  {isManagerOrHR && (
                    <>
                      <td className="px-6 py-4 whitespace-nowrap">
                        <span className={`px-2.5 py-1 rounded-full text-xs font-semibold ${ESTADO_PROYECTO_COLORS[estado]}`}>
                          {ESTADO_PROYECTO_LABELS[estado] || estado}
                        </span>
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap">
                        {item.phs_actual !== undefined && item.phs_actual !== null ? (
                          <div className="flex flex-col gap-1 items-start">
                            <div className="flex items-center gap-1.5">
                              <span
                                className={`px-2 py-0.5 rounded-full text-xs font-extrabold ${
                                  item.phs_actual >= 70
                                    ? 'bg-emerald-100 text-emerald-800'
                                    : item.phs_actual >= 55
                                    ? 'bg-amber-100 text-amber-800'
                                    : item.phs_actual >= 35
                                    ? 'bg-orange-100 text-orange-800'
                                    : 'bg-red-100 text-red-800'
                                }`}
                              >
                                {item.phs_actual} pts
                              </span>
                              <span className="text-[11px] font-semibold text-gray-500">
                                {item.nivel_riesgo_actual === 'SALUDABLE'
                                  ? '🟢'
                                  : item.nivel_riesgo_actual === 'LATENTE'
                                  ? '🟡'
                                  : item.nivel_riesgo_actual === 'ACTIVO'
                                  ? '🟠'
                                  : '🔴'}
                              </span>
                            </div>
                            {item.alerta_snapshot_pendiente?.requiere_snapshot && (
                              <span className="text-[10px] font-bold text-amber-700 bg-amber-50 px-1.5 py-0.5 rounded border border-amber-200">
                                ⚠️ Snapshot pendiente
                              </span>
                            )}
                          </div>
                        ) : (
                          <span className="text-xs text-gray-400 italic">Sin evaluar</span>
                        )}
                      </td>
                    </>
                  )}
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                    <div>{item.fecha_inicio_estimada ? formatDate(item.fecha_inicio_estimada) : '-'}</div>
                    {item.created_at && (
                      <div className="text-[11px] text-gray-400 mt-0.5">
                        Creado: {formatDate(item.created_at)}
                      </div>
                    )}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-600">
                    {item.equipo_asignaciones && item.equipo_asignaciones.length > 0
                      ? `${item.equipo_asignaciones.length} profesional(es)`
                      : 'Sin equipo'}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm font-medium space-x-3">
                    {tabActiva === 'activos' ? (
                      <>
                        <Link to={`/proyectos/${item.id}`} className="text-primary-600 hover:text-primary-900">
                          Ver Detalle
                        </Link>
                        {isManagerOrHR && (
                          <Link
                            to={`/proyectos/${item.id}?tab=financiacion`}
                            className="inline-flex items-center gap-1 text-emerald-700 hover:text-emerald-900 font-semibold"
                            title="Ver financiación del proyecto"
                          >
                            <DollarSign className="w-3.5 h-3.5" />
                            <span>Financiación</span>
                          </Link>
                        )}
                        {isRRHH && (
                          <>
                            <Link to={`/proyectos/${item.id}/editar`} className="text-gray-600 hover:text-gray-900">
                              Editar
                            </Link>
                            <button
                              onClick={() => handleMoverAPapelera(item.id, item.nombre)}
                              disabled={accionLoading === item.id}
                              className="text-rose-600 hover:text-rose-900 font-medium ml-2"
                              title="Mover a papelera de reciclaje"
                            >
                              {accionLoading === item.id ? 'Moviendo...' : 'Eliminar'}
                            </button>
                          </>
                        )}
                      </>
                    ) : (
                      isRRHH && (
                        <button
                          onClick={() => handleRestaurar(item.id, item.nombre)}
                          disabled={accionLoading === item.id}
                          className="text-emerald-600 hover:text-emerald-900 font-medium inline-flex items-center gap-1.5"
                        >
                          <RotateCcw className="w-3.5 h-3.5" />
                          {accionLoading === item.id ? 'Restaurando...' : 'Restaurar'}
                        </button>
                      )
                    )}
                  </td>
                </tr>
              );
            })
          ) : (
            <tr>
              <td colSpan={isManagerOrHR ? 7 : 5} className="px-6 py-8 text-center text-gray-500">
                {tabActiva === 'papelera'
                  ? 'No hay proyectos en la papelera de reciclaje.'
                  : 'No se encontraron proyectos con los filtros indicados.'}
              </td>
            </tr>
          )}
        </Table>
      )}

      <EntidadesGrupoModal
        isOpen={!!modalProyectosEstado}
        onClose={() => setModalProyectosEstado(null)}
        tipo="proyecto"
        titulo={modalProyectosEstado?.titulo || 'Proyectos'}
        subtitulo="Selecciona un proyecto de la tabla para ver todas sus propiedades"
        items={modalProyectosEstado?.items || []}
      />
    </div>
  );
}
