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
  tareas: ['tareas', 'proyecto-detalle', 'tablero-completo'],
  reuniones: ['reuniones', 'proyecto-detalle', 'tablero-completo'],
  proyectos: ['proyectos', 'proyecto-detalle', 'metricas-financieras-proyectos', 'tablero-completo'],
  recordatorios: ['recordatorios'],
  financiacion: ['financiacion', 'proyecto-detalle', 'metricas-financieras-proyectos', 'tablero-completo'],
  empresas: ['empresas', 'proyecto-detalle', 'tablero-completo'],
  personal: ['personal', 'invitaciones', 'proyecto-detalle', 'tablero-completo'],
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
