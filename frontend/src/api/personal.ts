import { Personal } from '../types';
import client from './client';

export const personalApi = {
  getAll: async () => {
    const { data } = await client.get<any>('/personal/');
    return (data?.results || data || []) as Personal[];
  },
  getById: async (id: string) => {
    const { data } = await client.get<Personal>(`/personal/${id}/`);
    return data;
  },
  create: async (personal: Partial<Personal> & { username?: string; password_temporal?: string; enviar_email_credenciales?: boolean }) => {
    const { data } = await client.post<Personal>('/personal/', personal);
    return data;
  },
  update: async (id: string, personal: Partial<Personal>) => {
    const { data } = await client.put<Personal>(`/personal/${id}/`, personal);
    return data;
  },
  delete: async (id: string) => {
    await client.delete(`/personal/${id}/`);
  },
  getMiPerfil: async () => {
    const { data } = await client.get<any>('/personal/mi_perfil/');
    return data;
  },
  updateMiPerfil: async (datos: { telefono?: string; email?: string; nombre?: string; apellido?: string }) => {
    const { data } = await client.patch<any>('/personal/mi_perfil/', datos);
    return data;
  },
  cambiarPassword: async (datos: { password_actual: string; password_nuevo: string; password_confirm: string }) => {
    const { data } = await client.post<{ ok: boolean; mensaje: string; debe_cambiar_password?: boolean; access?: string; refresh?: string }>('/personal/cambiar_password/', datos);
    return data;
  },
  generarClaveTemporal: async (id: string, datos?: { username?: string; password_temporal?: string; enviar_email?: boolean }) => {
    const { data } = await client.post<{
      ok: boolean;
      username: string;
      password_temporal: string;
      debe_cambiar_password: boolean;
      email_enviado: boolean;
      email_error?: string | null;
    }>(`/personal/${id}/generar-clave-temporal/`, datos || {});
    return data;
  },
};
