import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import {
  X,
  Layers,
  ExternalLink,
  Info,
  Building2,
  Briefcase,
  Calendar,
  DollarSign,
  Activity,
} from 'lucide-react';
import {
  Proyecto,
  Empresa,
  Reunion,
  Financiacion,
  SnapshotHistoricoItem,
  ESTADO_PROYECTO_LABELS,
  ESTADO_PROYECTO_COLORS,
  EstadoProyectoEnum,
  TIPO_SERVICIO_LABELS,
  TipoServicio,
  TIPO_TRABAJO_LABELS,
  TipoTrabajoFinanciacion,
  RESULTADO_REUNION_LABELS,
  ResultadoReunion,
  NIVEL_RIESGO_LABELS,
  NivelRiesgo,
} from '../../types';
import { formatDate } from '../../utils/formatters';

export type TipoEntidadModal = 'proyecto' | 'empresa' | 'reunion' | 'financiacion' | 'snapshot';

export interface EntidadesGrupoModalProps {
  isOpen: boolean;
  onClose: () => void;
  tipo: TipoEntidadModal;
  titulo: string;
  subtitulo?: string;
  items: any[];
  initialSelectedId?: string | null;
}

const getEntityId = (item: any, idx: number): string =>
  String(item?.id ?? item?.corte ?? item?.numero_corte ?? idx);

export const EntidadesGrupoModal: React.FC<EntidadesGrupoModalProps> = ({
  isOpen,
  onClose,
  tipo,
  titulo,
  subtitulo,
  items,
  initialSelectedId = null,
}) => {
  const [selectedId, setSelectedId] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) {
      setSelectedId(null);
      return;
    }
    if (initialSelectedId) {
      setSelectedId(String(initialSelectedId));
    } else if (items.length === 1) {
      setSelectedId(getEntityId(items[0], 0));
    } else {
      setSelectedId(null);
    }
  }, [isOpen, initialSelectedId, items]);

  if (!isOpen) return null;

  const selectedItem = items.find((it, i) => getEntityId(it, i) === selectedId) || null;

  const IconHeader = () => {
    switch (tipo) {
      case 'empresa':
        return <Building2 className="w-5 h-5 text-indigo-200" />;
      case 'proyecto':
        return <Briefcase className="w-5 h-5 text-indigo-200" />;
      case 'reunion':
        return <Calendar className="w-5 h-5 text-indigo-200" />;
      case 'financiacion':
        return <DollarSign className="w-5 h-5 text-indigo-200" />;
      case 'snapshot':
        return <Activity className="w-5 h-5 text-indigo-200" />;
      default:
        return <Layers className="w-5 h-5 text-indigo-200" />;
    }
  };

  const renderTable = () => {
    if (tipo === 'proyecto') {
      return (
        <table className="min-w-full divide-y divide-gray-200 text-sm">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Proyecto</th>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Empresa</th>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Estado</th>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Líder</th>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Fin Estimado</th>
              <th className="px-4 py-2.5 text-right text-xs font-bold text-gray-600 uppercase">Salud</th>
            </tr>
          </thead>
          <tbody className="bg-white divide-y divide-gray-100">
            {(items as Proyecto[]).map((p, idx) => {
              const id = getEntityId(p, idx);
              const isSel = selectedId === id;
              const est = (p.estado_actual?.estado as EstadoProyectoEnum) || EstadoProyectoEnum.OPORTUNIDAD;
              return (
                <tr
                  key={id}
                  onClick={() => setSelectedId(id)}
                  className={`cursor-pointer transition-colors ${isSel ? 'bg-indigo-50/90 ring-1 ring-inset ring-indigo-300' : 'hover:bg-gray-50'}`}
                >
                  <td className="px-4 py-2.5 font-semibold text-gray-900">{p.nombre}</td>
                  <td className="px-4 py-2.5 text-xs text-gray-700">
                    {p.empresa_razon_social || p.empresa_nombre_comercial || '-'}
                  </td>
                  <td className="px-4 py-2.5">
                    <span className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${ESTADO_PROYECTO_COLORS[est]}`}>
                      {ESTADO_PROYECTO_LABELS[est] || est}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-xs text-gray-700">{p.lider_proyecto_nombre || '-'}</td>
                  <td className="px-4 py-2.5 text-xs text-gray-600">
                    {p.fecha_fin_estimada ? formatDate(p.fecha_fin_estimada) : '-'}
                  </td>
                  <td className="px-4 py-2.5 text-right text-xs font-bold text-indigo-700">
                    {p.phs_actual != null ? `${p.phs_actual}/100` : '-'}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      );
    }

    if (tipo === 'empresa') {
      return (
        <table className="min-w-full divide-y divide-gray-200 text-sm">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Razón Social</th>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Nombre Comercial</th>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">CUIT</th>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Email</th>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Teléfono</th>
            </tr>
          </thead>
          <tbody className="bg-white divide-y divide-gray-100">
            {(items as Empresa[]).map((e, idx) => {
              const id = getEntityId(e, idx);
              const isSel = selectedId === id;
              return (
                <tr
                  key={id}
                  onClick={() => setSelectedId(id)}
                  className={`cursor-pointer transition-colors ${isSel ? 'bg-indigo-50/90 ring-1 ring-inset ring-indigo-300' : 'hover:bg-gray-50'}`}
                >
                  <td className="px-4 py-2.5 font-semibold text-gray-900">{e.razon_social}</td>
                  <td className="px-4 py-2.5 text-xs text-gray-700">{e.nombre_comercial || '-'}</td>
                  <td className="px-4 py-2.5 text-xs text-gray-600 font-mono">{e.cuit}</td>
                  <td className="px-4 py-2.5 text-xs text-gray-700">{e.email || '-'}</td>
                  <td className="px-4 py-2.5 text-xs text-gray-600">{e.telefono || '-'}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      );
    }

    if (tipo === 'reunion') {
      return (
        <table className="min-w-full divide-y divide-gray-200 text-sm">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Título / Motivo</th>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Proyecto</th>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Modalidad</th>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Fecha y Hora</th>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Estado</th>
            </tr>
          </thead>
          <tbody className="bg-white divide-y divide-gray-100">
            {(items as Reunion[]).map((r, idx) => {
              const id = getEntityId(r, idx);
              const isSel = selectedId === id;
              const fechaStr = r.fecha_hora_inicio || r.fecha_hora;
              return (
                <tr
                  key={id}
                  onClick={() => setSelectedId(id)}
                  className={`cursor-pointer transition-colors ${isSel ? 'bg-indigo-50/90 ring-1 ring-inset ring-indigo-300' : 'hover:bg-gray-50'}`}
                >
                  <td className="px-4 py-2.5 font-semibold text-gray-900">{r.titulo || r.motivo}</td>
                  <td className="px-4 py-2.5 text-xs text-gray-700">{r.proyecto_nombre || 'General'}</td>
                  <td className="px-4 py-2.5 text-xs text-gray-600">{r.tipo_reunion}</td>
                  <td className="px-4 py-2.5 text-xs text-gray-700">
                    {fechaStr ? new Date(fechaStr).toLocaleString('es-ES') : '-'}
                  </td>
                  <td className="px-4 py-2.5">
                    <span className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${r.completada ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'}`}>
                      {r.completada ? 'Realizada' : 'Pendiente'}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      );
    }

    if (tipo === 'financiacion') {
      return (
        <table className="min-w-full divide-y divide-gray-200 text-sm">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Proyecto</th>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Empresa</th>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Tipo</th>
              <th className="px-4 py-2.5 text-right text-xs font-bold text-gray-600 uppercase">Monto Total</th>
              <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Acuerdo</th>
            </tr>
          </thead>
          <tbody className="bg-white divide-y divide-gray-100">
            {(items as Financiacion[]).map((f, idx) => {
              const id = getEntityId(f, idx);
              const isSel = selectedId === id;
              return (
                <tr
                  key={id}
                  onClick={() => setSelectedId(id)}
                  className={`cursor-pointer transition-colors ${isSel ? 'bg-indigo-50/90 ring-1 ring-inset ring-indigo-300' : 'hover:bg-gray-50'}`}
                >
                  <td className="px-4 py-2.5 font-semibold text-gray-900">{f.proyecto_nombre || '-'}</td>
                  <td className="px-4 py-2.5 text-xs text-gray-700">{f.empresa_nombre || '-'}</td>
                  <td className="px-4 py-2.5 text-xs text-gray-600">
                    {f.tipo_trabajo_display || TIPO_TRABAJO_LABELS[f.tipo_trabajo as TipoTrabajoFinanciacion] || f.tipo_trabajo}
                  </td>
                  <td className="px-4 py-2.5 text-right font-bold text-gray-900">
                    {Number(f.monto_total).toLocaleString('es-AR', { minimumFractionDigits: 2 })} {f.moneda}
                  </td>
                  <td className="px-4 py-2.5 text-xs text-gray-600">{formatDate(f.fecha_acuerdo)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      );
    }

    return (
      <table className="min-w-full divide-y divide-gray-200 text-sm">
        <thead className="bg-gray-50">
          <tr>
            <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Corte</th>
            <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Fecha</th>
            <th className="px-4 py-2.5 text-right text-xs font-bold text-gray-600 uppercase">Salud General</th>
            <th className="px-4 py-2.5 text-right text-xs font-bold text-gray-600 uppercase">Recuperación</th>
            <th className="px-4 py-2.5 text-right text-xs font-bold text-gray-600 uppercase">Demoras Cliente</th>
            <th className="px-4 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Riesgo</th>
          </tr>
        </thead>
        <tbody className="bg-white divide-y divide-gray-100">
          {(items as SnapshotHistoricoItem[]).map((s, idx) => {
            const id = getEntityId(s, idx);
            const isSel = selectedId === id;
            return (
              <tr
                key={id}
                onClick={() => setSelectedId(id)}
                className={`cursor-pointer transition-colors ${isSel ? 'bg-indigo-50/90 ring-1 ring-inset ring-indigo-300' : 'hover:bg-gray-50'}`}
              >
                <td className="px-4 py-2.5 font-semibold text-gray-900">Corte #{s.numero_corte}</td>
                <td className="px-4 py-2.5 text-xs text-gray-700">{s.fecha}</td>
                <td className="px-4 py-2.5 text-right font-bold text-indigo-700">{s.phs} / 100</td>
                <td className="px-4 py-2.5 text-right text-xs font-semibold text-emerald-700">{s.csi}</td>
                <td className="px-4 py-2.5 text-right text-xs font-semibold text-rose-700">
                  {Math.round((s.rfc ?? 0) * 100)}%
                </td>
                <td className="px-4 py-2.5 text-xs text-gray-700">
                  {NIVEL_RIESGO_LABELS[s.nivel_riesgo as NivelRiesgo] || s.nivel_riesgo}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    );
  };

  const renderDetails = () => {
    if (!selectedItem) {
      return (
        <div className="p-4 bg-gray-50 border border-dashed border-gray-300 rounded-xl text-xs text-gray-500 flex items-center gap-2">
          <Info className="w-4 h-4 text-indigo-500 shrink-0" />
          <span>Selecciona cualquier fila de la tabla superior para inspeccionar todas sus propiedades y detalles.</span>
        </div>
      );
    }

    if (tipo === 'proyecto') {
      const p = selectedItem as Proyecto;
      const est = (p.estado_actual?.estado as EstadoProyectoEnum) || EstadoProyectoEnum.OPORTUNIDAD;
      const servicios = Array.isArray(p.tipo_servicio)
        ? p.tipo_servicio.map(s => (s === 'OTRO' && p.tipo_servicio_otro ? `Otro (${p.tipo_servicio_otro})` : TIPO_SERVICIO_LABELS[s as TipoServicio] || s)).join(', ')
        : '-';
      return (
        <div className="p-4 bg-indigo-50/40 border border-indigo-200 rounded-xl space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-indigo-100 pb-2.5">
            <div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-600">Propiedades del Proyecto</span>
              <h3 className="text-base font-bold text-gray-900">{p.nombre}</h3>
            </div>
            <div className="flex items-center gap-2">
              <Link
                to={`/proyectos/${p.id}?tab=financiacion`}
                onClick={onClose}
                className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white inline-flex items-center gap-1"
              >
                <DollarSign className="w-3.5 h-3.5" />
                <span>Financiación</span>
              </Link>
              <Link
                to={`/proyectos/${p.id}`}
                onClick={onClose}
                className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white inline-flex items-center gap-1"
              >
                <span>Abrir Ficha</span>
                <ExternalLink className="w-3.5 h-3.5" />
              </Link>
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
            <div><span className="text-gray-500 block">Empresa</span><strong className="text-gray-900">{p.empresa_razon_social || p.empresa_nombre_comercial || '-'}</strong></div>
            <div><span className="text-gray-500 block">Estado actual</span><strong className="text-gray-900">{ESTADO_PROYECTO_LABELS[est] || est}</strong></div>
            <div><span className="text-gray-500 block">Líder del Proyecto</span><strong className="text-gray-900">{p.lider_proyecto_nombre || 'Sin asignar'}</strong></div>
            <div><span className="text-gray-500 block">Inicio estimado</span><strong className="text-gray-900">{p.fecha_inicio_estimada ? formatDate(p.fecha_inicio_estimada) : '-'}</strong></div>
            <div><span className="text-gray-500 block">Fin estimado</span><strong className="text-gray-900">{p.fecha_fin_estimada ? formatDate(p.fecha_fin_estimada) : '-'}</strong></div>
            <div><span className="text-gray-500 block">Equipo asignado</span><strong className="text-gray-900">{p.equipo_asignaciones?.length || 0} integrante(s)</strong></div>
            <div className="sm:col-span-2"><span className="text-gray-500 block">Tipos de servicio</span><strong className="text-gray-900">{servicios || '-'}</strong></div>
            <div><span className="text-gray-500 block">Salud del Proyecto</span><strong className="text-indigo-700">{p.phs_actual != null ? `${p.phs_actual}/100` : 'Sin evaluar'}</strong></div>
            {p.descripcion && (
              <div className="sm:col-span-3"><span className="text-gray-500 block">Descripción</span><p className="text-gray-800 whitespace-pre-line">{p.descripcion}</p></div>
            )}
            {p.notas && (
              <div className="sm:col-span-3"><span className="text-gray-500 block">Notas</span><p className="text-gray-700">{p.notas}</p></div>
            )}
          </div>
        </div>
      );
    }

    if (tipo === 'empresa') {
      const e = selectedItem as Empresa;
      return (
        <div className="p-4 bg-indigo-50/40 border border-indigo-200 rounded-xl space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-indigo-100 pb-2.5">
            <div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-600">Propiedades de la Empresa</span>
              <h3 className="text-base font-bold text-gray-900">{e.razon_social}</h3>
            </div>
            <Link
              to={`/empresas/${e.id}/editar`}
              onClick={onClose}
              className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white inline-flex items-center gap-1"
            >
              <span>Editar Empresa</span>
              <ExternalLink className="w-3.5 h-3.5" />
            </Link>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
            <div><span className="text-gray-500 block">Nombre comercial</span><strong className="text-gray-900">{e.nombre_comercial || '-'}</strong></div>
            <div><span className="text-gray-500 block">CUIT</span><strong className="text-gray-900 font-mono">{e.cuit}</strong></div>
            <div><span className="text-gray-500 block">Email</span><strong className="text-gray-900">{e.email || '-'}</strong></div>
            <div><span className="text-gray-500 block">Teléfono</span><strong className="text-gray-900">{e.telefono || '-'}</strong></div>
            <div><span className="text-gray-500 block">Dirección</span><strong className="text-gray-900">{e.direccion || '-'}</strong></div>
            <div><span className="text-gray-500 block">Sitio web</span><strong className="text-gray-900">{e.sitio_web || 'No informado'}</strong></div>
            {e.contactos && e.contactos.length > 0 && (
              <div className="sm:col-span-3">
                <span className="text-gray-500 block mb-1">Contactos ({e.contactos.length})</span>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {e.contactos.map((c, idx) => (
                    <div key={c.id || idx} className="p-2 bg-white border border-gray-200 rounded-lg">
                      <div className="font-semibold text-gray-900">{c.nombre} {c.es_principal ? '• Principal' : ''}</div>
                      <div className="text-[11px] text-gray-600">{c.cargo} • {c.email} • {c.telefono}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      );
    }

    if (tipo === 'reunion') {
      const r = selectedItem as Reunion;
      const fechaIni = r.fecha_hora_inicio || r.fecha_hora;
      return (
        <div className="p-4 bg-indigo-50/40 border border-indigo-200 rounded-xl space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-indigo-100 pb-2.5">
            <div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-600">Propiedades de la Reunión</span>
              <h3 className="text-base font-bold text-gray-900">{r.titulo || r.motivo}</h3>
            </div>
            <div className="flex items-center gap-2">
              <Link
                to="/calendario"
                onClick={onClose}
                className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-white border border-gray-300 text-gray-700 hover:bg-gray-100"
              >
                Ver en Calendario
              </Link>
              <Link
                to={`/reuniones/${r.id}/editar`}
                onClick={onClose}
                className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white inline-flex items-center gap-1"
              >
                <span>Abrir Reunión</span>
                <ExternalLink className="w-3.5 h-3.5" />
              </Link>
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
            <div><span className="text-gray-500 block">Proyecto</span><strong className="text-gray-900">{r.proyecto_nombre || 'Sin proyecto'}</strong></div>
            <div><span className="text-gray-500 block">Modalidad</span><strong className="text-gray-900">{r.tipo_reunion}</strong></div>
            <div><span className="text-gray-500 block">Estado</span><strong className="text-gray-900">{r.completada ? 'Realizada' : 'Pendiente'}</strong></div>
            <div><span className="text-gray-500 block">Inicio</span><strong className="text-gray-900">{fechaIni ? new Date(fechaIni).toLocaleString('es-ES') : '-'}</strong></div>
            <div><span className="text-gray-500 block">Ubicación / Enlace</span><strong className="text-gray-900 break-all">{r.ubicacion || '-'}</strong></div>
            <div><span className="text-gray-500 block">Organizador</span><strong className="text-gray-900">{r.creado_por_nombre || '-'}</strong></div>
            {r.resultado && (
              <div><span className="text-gray-500 block">Resultado</span><strong className="text-gray-900">{RESULTADO_REUNION_LABELS[r.resultado as ResultadoReunion] || r.resultado}</strong></div>
            )}
            {r.descripcion && (
              <div className="sm:col-span-3"><span className="text-gray-500 block">Agenda / Descripción</span><p className="text-gray-800 whitespace-pre-line">{r.descripcion}</p></div>
            )}
            {r.compromisos && (
              <div className="sm:col-span-3"><span className="text-gray-500 block">Compromisos</span><p className="text-gray-800 whitespace-pre-line">{r.compromisos}</p></div>
            )}
          </div>
        </div>
      );
    }

    if (tipo === 'financiacion') {
      const f = selectedItem as Financiacion;
      const pagadas = (f.cuotas || []).filter(c => c.estado === 'PAGADO').length;
      return (
        <div className="p-4 bg-indigo-50/40 border border-indigo-200 rounded-xl space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-indigo-100 pb-2.5">
            <div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-600">Propiedades de la Financiación</span>
              <h3 className="text-base font-bold text-gray-900">{f.proyecto_nombre || 'Plan Financiero'}</h3>
            </div>
            <div className="flex items-center gap-2">
              {f.proyecto_id && (
                <Link
                  to={`/proyectos/${f.proyecto_id}?tab=financiacion`}
                  onClick={onClose}
                  className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-white border border-gray-300 text-gray-700 hover:bg-gray-100"
                >
                  Ir al Proyecto
                </Link>
              )}
              <Link
                to={`/financiacion/${f.id}/editar`}
                onClick={onClose}
                className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white inline-flex items-center gap-1"
              >
                <span>Editar Plan</span>
                <ExternalLink className="w-3.5 h-3.5" />
              </Link>
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
            <div><span className="text-gray-500 block">Empresa</span><strong className="text-gray-900">{f.empresa_nombre || '-'}</strong></div>
            <div><span className="text-gray-500 block">Monto Total</span><strong className="text-gray-900">{Number(f.monto_total).toLocaleString('es-AR', { minimumFractionDigits: 2 })} {f.moneda}</strong></div>
            <div><span className="text-gray-500 block">Fecha de Acuerdo</span><strong className="text-gray-900">{formatDate(f.fecha_acuerdo)}</strong></div>
            <div><span className="text-gray-500 block">Tipo de Trabajo</span><strong className="text-gray-900">{f.tipo_trabajo_display || TIPO_TRABAJO_LABELS[f.tipo_trabajo as TipoTrabajoFinanciacion] || f.tipo_trabajo}</strong></div>
            <div><span className="text-gray-500 block">Cuotas / Ítems</span><strong className="text-gray-900">{pagadas} de {f.cuotas?.length || f.cantidad_cuotas || 0} pagadas</strong></div>
            {f.monto_usd && (
              <div><span className="text-gray-500 block">Referencia en USD</span><strong className="text-emerald-700">US$ {f.monto_usd} (Cotiz. {f.cotizacion_usd || '-'})</strong></div>
            )}
            {f.notas && (
              <div className="sm:col-span-3"><span className="text-gray-500 block">Notas</span><p className="text-gray-800">{f.notas}</p></div>
            )}
          </div>
        </div>
      );
    }

    const s = selectedItem as SnapshotHistoricoItem;
    return (
      <div className="p-4 bg-indigo-50/40 border border-indigo-200 rounded-xl space-y-3">
        <div className="border-b border-indigo-100 pb-2.5">
          <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-600">Propiedades de la Evaluación de Seguimiento</span>
          <h3 className="text-base font-bold text-gray-900">Corte #{s.numero_corte} — {s.fecha}</h3>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 text-xs">
          <div><span className="text-gray-500 block">Salud General</span><strong className="text-indigo-700">{s.phs} / 100 pts</strong></div>
          <div><span className="text-gray-500 block">Nivel de Riesgo</span><strong className="text-gray-900">{NIVEL_RIESGO_LABELS[s.nivel_riesgo as NivelRiesgo] || s.nivel_riesgo}</strong></div>
          <div><span className="text-gray-500 block">Capacidad de Recuperación</span><strong className="text-gray-900">{s.csi}</strong></div>
          <div><span className="text-gray-500 block">Cumplimiento de Plazos</span><strong className="text-gray-900">{s.spi}</strong></div>
          <div><span className="text-gray-500 block">Eficiencia de Presupuesto</span><strong className="text-gray-900">{s.cpi}</strong></div>
          <div><span className="text-gray-500 block">Demoras del Cliente</span><strong className="text-gray-900">{Math.round((s.rfc ?? 0) * 100)}%</strong></div>
          <div><span className="text-gray-500 block">Autonomía del Equipo</span><strong className="text-gray-900">{Math.round((s.n4_empoderamiento ?? 0) * 100)}%</strong></div>
          <div><span className="text-gray-500 block">Clima del Cliente</span><strong className="text-gray-900">{s.s_cliente}</strong></div>
        </div>
      </div>
    );
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-xs p-4 overflow-y-auto"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-2xl shadow-2xl w-full max-w-5xl max-h-[90vh] flex flex-col overflow-hidden border border-gray-200"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between bg-gradient-to-r from-indigo-900 via-indigo-800 to-blue-900 text-white">
          <div className="flex items-center gap-3 min-w-0">
            <div className="p-2 bg-white/10 rounded-xl shrink-0">
              <IconHeader />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-base sm:text-lg font-bold truncate">{titulo}</h2>
                <span className="px-2.5 py-0.5 rounded-full text-xs font-extrabold bg-white/20 text-white">
                  {items.length} {items.length === 1 ? 'registro' : 'registros'}
                </span>
              </div>
              {subtitulo && <p className="text-xs text-indigo-200 truncate mt-0.5">{subtitulo}</p>}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 text-indigo-200 hover:text-white rounded-lg hover:bg-white/10 transition-colors cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-auto p-4 sm:p-6 space-y-4">
          {items.length === 0 ? (
            <div className="py-12 text-center text-sm text-gray-500 italic">
              No hay registros disponibles en esta selección.
            </div>
          ) : (
            <>
              <div className="border border-gray-200 rounded-xl overflow-x-auto max-h-64 overflow-y-auto">
                {renderTable()}
              </div>
              {renderDetails()}
            </>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3 bg-gray-50 border-t border-gray-200 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-xs font-semibold text-gray-700 bg-white border border-gray-300 rounded-xl hover:bg-gray-100 cursor-pointer"
          >
            Cerrar
          </button>
        </div>
      </div>
    </div>
  );
};

export default EntidadesGrupoModal;
