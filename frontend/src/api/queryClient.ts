import { QueryClient } from '@tanstack/react-query';

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 2 * 60 * 1000, // 2 minutos de datos frescos al cambiar entre páginas
      gcTime: 15 * 60 * 1000,   // 15 minutos en memoria antes de liberar caché inactiva
      refetchOnWindowFocus: false,
      refetchOnReconnect: true,
      retry: 1,
    },
  },
});

export type CacheScope =
  | 'calendario'
  | 'tareas'
  | 'reuniones'
  | 'proyectos'
  | 'recordatorios'
  | 'financiacion'
  | 'empresas'
  | 'personal';

const SCOPE_PREFIXES: Record<CacheScope, string[]> = {
  calendario: ['calendario-eventos'],
  tareas: ['tareas'],
  reuniones: ['reuniones'],
  proyectos: ['proyectos', 'metricas-financieras-proyectos'],
  recordatorios: ['recordatorios'],
  financiacion: ['financiacion', 'metricas-financieras-proyectos'],
  empresas: ['empresas'],
  personal: ['personal', 'invitaciones'],
};

/**
 * Invalida de forma selectiva las cachés relacionadas tras crear, editar o eliminar registros,
 * manteniendo sincronizados el Calendario, Tareas, Proyectos y Reuniones sin perder velocidad.
 */
export function invalidateAppCaches(scopes: CacheScope[]) {
  const uniquePrefixes = new Set<string>();
  scopes.forEach((s) => {
    (SCOPE_PREFIXES[s] || []).forEach((prefix) => uniquePrefixes.add(prefix));
  });
  uniquePrefixes.forEach((prefix) => {
    queryClient.invalidateQueries({ queryKey: [prefix] });
  });
}
