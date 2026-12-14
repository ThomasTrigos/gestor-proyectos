import React, { useState, useRef, useEffect, useMemo } from 'react';
import { Crown, UserCheck, UserPlus, ChevronDown, Check } from 'lucide-react';
import { Personal } from '../../types';

interface EquipoCandidate {
  id: string;
  nombre: string;
  apellido: string;
  cargo?: string;
  es_lider?: boolean;
}

interface ProfesionalAssignmentSelectProps {
  value: string;
  onChange: (personalId: string) => void;
  liderId?: string | null;
  equipoProyecto?: EquipoCandidate[];
  personalList?: Personal[];
  incluirNoMiembros?: boolean;
  placeholder?: string;
}

type CategoriaProfesional = 'LIDER' | 'MIEMBRO' | 'NO_MIEMBRO';

interface OpcionOrdenada {
  id: string;
  nombreCompleto: string;
  cargo: string;
  categoria: CategoriaProfesional;
}

export const ProfesionalAssignmentSelect: React.FC<ProfesionalAssignmentSelectProps> = ({
  value,
  onChange,
  liderId,
  equipoProyecto = [],
  personalList = [],
  incluirNoMiembros = false,
  placeholder = 'Seleccione un profesional...',
}) => {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const opciones = useMemo<OpcionOrdenada[]>(() => {
    const equipoIds = new Set(equipoProyecto.map(e => String(e.id)));
    const liderMatch = equipoProyecto.find(e => e.es_lider);
    const liderEfectivoId = liderId ? String(liderId) : (liderMatch ? String(liderMatch.id) : null);

    const mapa = new Map<string, OpcionOrdenada>();

    for (const eq of equipoProyecto) {
      const pid = String(eq.id);
      const esLider = Boolean(eq.es_lider || (liderEfectivoId && pid === liderEfectivoId));
      mapa.set(pid, {
        id: pid,
        nombreCompleto: `${eq.nombre} ${eq.apellido}`.trim(),
        cargo: eq.cargo || '',
        categoria: esLider ? 'LIDER' : 'MIEMBRO',
      });
    }

    if (incluirNoMiembros) {
      for (const p of personalList) {
        const pid = String(p.id);
        if (!mapa.has(pid)) {
          const esLider = Boolean(liderEfectivoId && pid === liderEfectivoId);
          const categoria: CategoriaProfesional = esLider
            ? 'LIDER'
            : equipoIds.has(pid)
            ? 'MIEMBRO'
            : 'NO_MIEMBRO';
          mapa.set(pid, {
            id: pid,
            nombreCompleto: `${p.nombre} ${p.apellido}`.trim(),
            cargo: p.cargo || '',
            categoria,
          });
        }
      }
    }

    const prioridad: Record<CategoriaProfesional, number> = {
      LIDER: 0,
      MIEMBRO: 1,
      NO_MIEMBRO: 2,
    };

    return Array.from(mapa.values()).sort((a, b) => {
      const diff = prioridad[a.categoria] - prioridad[b.categoria];
      if (diff !== 0) return diff;
      return a.nombreCompleto.localeCompare(b.nombreCompleto, 'es');
    });
  }, [liderId, equipoProyecto, personalList, incluirNoMiembros]);

  const seleccionada = opciones.find(o => o.id === String(value)) || null;

  const renderIcono = (cat: CategoriaProfesional) => {
    if (cat === 'LIDER') {
      return (
        <span title="Líder del Proyecto" className="inline-flex shrink-0">
          <Crown className="w-4 h-4 text-amber-500" />
        </span>
      );
    }
    if (cat === 'MIEMBRO') {
      return (
        <span title="Miembro del Proyecto" className="inline-flex shrink-0">
          <UserCheck className="w-4 h-4 text-emerald-600" />
        </span>
      );
    }
    return (
      <span title="No pertenece aún al proyecto" className="inline-flex shrink-0">
        <UserPlus className="w-4 h-4 text-slate-400" />
      </span>
    );
  };

  const renderBadge = (cat: CategoriaProfesional) => {
    if (cat === 'LIDER') {
      return (
        <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 border border-amber-200 shrink-0">
          Líder
        </span>
      );
    }
    if (cat === 'MIEMBRO') {
      return (
        <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 shrink-0">
          Miembro
        </span>
      );
    }
    return (
      <span className="text-[10px] font-medium px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 border border-slate-200 shrink-0">
        No miembro
      </span>
    );
  };

  const grupos: { key: CategoriaProfesional; titulo: string }[] = [
    { key: 'LIDER', titulo: 'Líder del Proyecto' },
    { key: 'MIEMBRO', titulo: 'Miembros del Equipo' },
    { key: 'NO_MIEMBRO', titulo: 'Otros Profesionales (Se agregarán al proyecto)' },
  ];

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen(prev => !prev)}
        className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500 flex items-center justify-between gap-2 text-left cursor-pointer hover:border-gray-400 transition-colors"
      >
        {seleccionada ? (
          <div className="flex items-center gap-2 min-w-0 flex-1">
            {renderIcono(seleccionada.categoria)}
            <span className="truncate font-medium text-gray-900">
              {seleccionada.nombreCompleto}
              {seleccionada.cargo ? ` (${seleccionada.cargo})` : ''}
            </span>
            {renderBadge(seleccionada.categoria)}
          </div>
        ) : (
          <span className="text-gray-400 truncate">{placeholder}</span>
        )}
        <ChevronDown className={`w-4 h-4 text-gray-400 shrink-0 transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>

      {open && (
        <div className="absolute z-50 mt-1 w-full bg-white border border-gray-200 rounded-xl shadow-xl max-h-64 overflow-y-auto py-1">
          {opciones.length === 0 ? (
            <div className="px-3 py-3 text-xs text-gray-500 text-center italic">
              No hay profesionales disponibles.
            </div>
          ) : (
            grupos.map(g => {
              const items = opciones.filter(o => o.categoria === g.key);
              if (items.length === 0) return null;
              return (
                <div key={g.key} className="py-1">
                  <div className="px-3 py-1 text-[10px] font-bold uppercase tracking-wider text-gray-400 bg-gray-50/80 border-y border-gray-100 first:border-t-0">
                    {g.titulo}
                  </div>
                  {items.map(op => {
                    const isSelected = op.id === String(value);
                    return (
                      <button
                        key={op.id}
                        type="button"
                        onClick={() => {
                          onChange(op.id);
                          setOpen(false);
                        }}
                        className={`w-full px-3 py-2 text-left text-sm flex items-center justify-between gap-2 transition-colors cursor-pointer ${
                          isSelected
                            ? 'bg-indigo-50 text-indigo-900 font-semibold'
                            : 'text-gray-700 hover:bg-gray-50'
                        }`}
                      >
                        <div className="flex items-center gap-2 min-w-0 flex-1">
                          {renderIcono(op.categoria)}
                          <div className="min-w-0 flex-1">
                            <div className="truncate">{op.nombreCompleto}</div>
                            {op.cargo && (
                              <div className="text-[11px] text-gray-400 truncate">{op.cargo}</div>
                            )}
                          </div>
                        </div>
                        <div className="flex items-center gap-1.5 shrink-0">
                          {renderBadge(op.categoria)}
                          {isSelected && <Check className="w-4 h-4 text-indigo-600" />}
                        </div>
                      </button>
                    );
                  })}
                </div>
              );
            })
          )}
        </div>
      )}
    </div>
  );
};

export default ProfesionalAssignmentSelect;
