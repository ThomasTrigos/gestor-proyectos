import client from './client';

export interface PaisCatalogo {
  code: string;
  name: string;
}

export interface ConfiguracionSeguridad {
  id: string;
  geoip_activo: boolean;
  paises_permitidos: string[];
  ips_lista_blanca: string;
  fail2ban_activo: boolean;
  ventana_observacion_minutos: number;
  max_intentos_cuenta: number;
  minutos_bloqueo_cuenta: number;
  max_intentos_ip_global: number;
  minutos_bloqueo_ip: number;
  honeypot_activo: boolean;
  updated_at: string;
  sesion_actual?: {
    ip_address: string;
    pais: string;
    pais_nombre: string;
    es_local: boolean;
  };
  catalogo_paises?: PaisCatalogo[];
  overrides_entorno?: {
    geoip_forzado_off: boolean;
    fail2ban_forzado_off: boolean;
  };
}

export interface BloqueoSeguridad {
  id: string;
  tipo: 'CUENTA_IP' | 'IP_GLOBAL' | 'HONEYPOT' | 'MANUAL';
  tipo_display: string;
  ip_address: string;
  identificador: string;
  pais: string;
  pais_nombre: string;
  motivo: string;
  intentos: number;
  activo: boolean;
  esta_vigente: boolean;
  minutos_restantes: number;
  creado_en: string;
  expira_en: string;
  desbloqueado_en: string | null;
  desbloqueado_por: string | null;
  desbloqueado_por_nombre: string | null;
}

export interface ResumenBloqueos {
  activos_total: number;
  activos_cuenta_ip: number;
  activos_ip_global: number;
  activos_honeypot: number;
  eventos_geoip_24h: number;
}

export interface PaginatedBloqueos {
  count: number;
  next: string | null;
  previous: string | null;
  results: BloqueoSeguridad[];
  resumen?: ResumenBloqueos;
}

export const seguridadApi = {
  getConfiguracion: async (): Promise<ConfiguracionSeguridad> => {
    const response = await client.get<ConfiguracionSeguridad>('/seguridad/configuracion/');
    return response.data;
  },

  updateConfiguracion: async (
    payload: Partial<ConfiguracionSeguridad>
  ): Promise<ConfiguracionSeguridad> => {
    const response = await client.patch<ConfiguracionSeguridad>('/seguridad/configuracion/', payload);
    return response.data;
  },

  getBloqueos: async (params?: {
    estado?: 'activos' | 'historial' | 'todos';
    tipo?: string;
    search?: string;
    page?: number;
  }): Promise<PaginatedBloqueos> => {
    const response = await client.get<PaginatedBloqueos>('/seguridad/bloqueos/', { params });
    return response.data;
  },

  desbloquear: async (id: string): Promise<{ ok: boolean; mensaje: string; bloqueo: BloqueoSeguridad }> => {
    const response = await client.post(`/seguridad/bloqueos/${id}/desbloquear/`);
    return response.data;
  },

  desbloquearTodos: async (): Promise<{ ok: boolean; desbloqueados: number; mensaje: string }> => {
    const response = await client.post('/seguridad/bloqueos/desbloquear-todos/');
    return response.data;
  },

  bloquearManual: async (payload: {
    ip_address: string;
    identificador?: string;
    motivo?: string;
    minutos?: number;
  }): Promise<BloqueoSeguridad> => {
    const response = await client.post<BloqueoSeguridad>('/seguridad/bloqueos/bloquear-manual/', payload);
    return response.data;
  },
};
