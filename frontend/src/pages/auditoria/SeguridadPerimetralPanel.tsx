import React, { useState, useEffect, useCallback } from 'react';
import {
  seguridadApi,
  BloqueoSeguridad,
  ConfiguracionSeguridad,
  ResumenBloqueos,
} from '../../api/seguridad';
import Card from '../../components/ui/Card';
import Button from '../../components/ui/Button';
import Input from '../../components/ui/Input';
import Badge from '../../components/ui/Badge';
import LoadingSpinner from '../../components/ui/LoadingSpinner';
import {
  Shield,
  ShieldAlert,
  ShieldCheck,
  Globe,
  Unlock,
  Lock,
  RefreshCw,
  Save,
  Plus,
  CheckCircle2,
  AlertCircle,
  RotateCcw,
  Search,
} from 'lucide-react';

const PAISES_CONO_SUR = ['AR', 'UY', 'CL', 'PY', 'BO'];

interface Props {
  onActiveCountChange?: (count: number) => void;
}

export const SeguridadPerimetralPanel: React.FC<Props> = ({ onActiveCountChange }) => {
  const [config, setConfig] = useState<ConfiguracionSeguridad | null>(null);
  const [bloqueos, setBloqueos] = useState<BloqueoSeguridad[]>([]);
  const [resumen, setResumen] = useState<ResumenBloqueos>({
    activos_total: 0,
    activos_cuenta_ip: 0,
    activos_ip_global: 0,
    activos_honeypot: 0,
    eventos_geoip_24h: 0,
  });

  const [estadoFiltro, setEstadoFiltro] = useState<'activos' | 'historial' | 'todos'>('activos');
  const [busqueda, setBusqueda] = useState('');
  const [loading, setLoading] = useState(true);
  const [savingConfig, setSavingConfig] = useState(false);
  const [unblockingId, setUnblockingId] = useState<string | null>(null);
  const [unblockingAll, setUnblockingAll] = useState(false);
  const [feedback, setFeedback] = useState<{ tipo: 'exito' | 'error'; texto: string } | null>(null);

  // Estado para agregar código ISO personalizado y bloqueo manual
  const [nuevoCodigoPais, setNuevoCodigoPais] = useState('');
  const [mostrarFormManual, setMostrarFormManual] = useState(false);
  const [manualIp, setManualIp] = useState('');
  const [manualIdent, setManualIdent] = useState('');
  const [manualMinutos, setManualMinutos] = useState(60);
  const [manualMotivo, setManualMotivo] = useState('');
  const [creandoManual, setCreandoManual] = useState(false);

  const cargarBloqueos = useCallback(
    async (filtroActual = estadoFiltro, searchActual = busqueda) => {
      const data = await seguridadApi.getBloqueos({
        estado: filtroActual,
        search: searchActual.trim() || undefined,
      });
      setBloqueos(data.results || []);
      if (data.resumen) {
        setResumen(data.resumen);
        onActiveCountChange?.(data.resumen.activos_total);
      }
    },
    [estadoFiltro, busqueda, onActiveCountChange]
  );

  const cargarTodo = useCallback(async () => {
    setLoading(true);
    try {
      const [cfgData, blqData] = await Promise.all([
        seguridadApi.getConfiguracion(),
        seguridadApi.getBloqueos({
          estado: estadoFiltro,
          search: busqueda.trim() || undefined,
        }),
      ]);
      setConfig(cfgData);
      setBloqueos(blqData.results || []);
      if (blqData.resumen) {
        setResumen(blqData.resumen);
        onActiveCountChange?.(blqData.resumen.activos_total);
      }
    } catch (err: any) {
      setFeedback({
        tipo: 'error',
        texto:
          err?.response?.data?.error ||
          err?.response?.data?.detail ||
          'No se pudo cargar el estado de seguridad perimetral.',
      });
    } finally {
      setLoading(false);
    }
  }, [estadoFiltro, busqueda, onActiveCountChange]);

  useEffect(() => {
    cargarTodo();
  }, [cargarTodo]);

  const handleDesbloquearUno = async (item: BloqueoSeguridad) => {
    setUnblockingId(item.id);
    setFeedback(null);
    try {
      const res = await seguridadApi.desbloquear(item.id);
      setFeedback({ tipo: 'exito', texto: res.mensaje });
      await cargarBloqueos();
    } catch (err: any) {
      setFeedback({
        tipo: 'error',
        texto: err?.response?.data?.error || 'No fue posible desbloquear el registro.',
      });
    } finally {
      setUnblockingId(null);
    }
  };

  const handleDesbloquearTodos = async () => {
    if (!window.confirm('¿Confirmás liberar todas las IPs y cuentas actualmente bloqueadas?')) {
      return;
    }
    setUnblockingAll(true);
    setFeedback(null);
    try {
      const res = await seguridadApi.desbloquearTodos();
      setFeedback({ tipo: 'exito', texto: res.mensaje });
      await cargarBloqueos();
    } catch (err: any) {
      setFeedback({
        tipo: 'error',
        texto: err?.response?.data?.error || 'No fue posible ejecutar el desbloqueo masivo.',
      });
    } finally {
      setUnblockingAll(false);
    }
  };

  const handleTogglePais = (code: string) => {
    if (!config) return;
    const actual = new Set(config.paises_permitidos || []);
    if (actual.has(code)) {
      if (actual.size <= 1) {
        setFeedback({
          tipo: 'error',
          texto: 'Debe mantener al menos un país habilitado o desactivar el interruptor GeoIP.',
        });
        return;
      }
      actual.delete(code);
    } else {
      actual.add(code);
    }
    setConfig({ ...config, paises_permitidos: Array.from(actual) });
  };

  const handleAgregarPaisManual = () => {
    if (!config) return;
    const code = nuevoCodigoPais.trim().toUpperCase();
    if (code.length !== 2 || !/^[A-Z]{2}$/.test(code)) {
      setFeedback({
        tipo: 'error',
        texto: 'Ingrese un código ISO-3166-1 válido de 2 letras (ej. AR, UY, BR, ES).',
      });
      return;
    }
    const actual = new Set(config.paises_permitidos || []);
    actual.add(code);
    setConfig({ ...config, paises_permitidos: Array.from(actual) });
    setNuevoCodigoPais('');
  };

  const handleRestaurarConoSur = () => {
    if (!config) return;
    setConfig({ ...config, geoip_activo: true, paises_permitidos: [...PAISES_CONO_SUR] });
  };

  const handleGuardarConfiguracion = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!config) return;
    setSavingConfig(true);
    setFeedback(null);
    try {
      const actualizada = await seguridadApi.updateConfiguracion({
        geoip_activo: config.geoip_activo,
        paises_permitidos: config.paises_permitidos,
        ips_lista_blanca: config.ips_lista_blanca,
        fail2ban_activo: config.fail2ban_activo,
        ventana_observacion_minutos: Number(config.ventana_observacion_minutos),
        max_intentos_cuenta: Number(config.max_intentos_cuenta),
        minutos_bloqueo_cuenta: Number(config.minutos_bloqueo_cuenta),
        max_intentos_ip_global: Number(config.max_intentos_ip_global),
        minutos_bloqueo_ip: Number(config.minutos_bloqueo_ip),
        honeypot_activo: config.honeypot_activo,
      });
      setConfig(actualizada);
      setFeedback({
        tipo: 'exito',
        texto: 'Política de Seguridad Perimetral (GeoIP y Fail2Ban) actualizada y aplicada en tiempo real.',
      });
    } catch (err: any) {
      const data = err?.response?.data;
      const msg =
        data?.error ||
        data?.detail ||
        (typeof data === 'object' && data ? Object.values(data).flat().join(' ') : null) ||
        'Error al guardar la configuración de seguridad.';
      setFeedback({ tipo: 'error', texto: String(msg) });
    } finally {
      setSavingConfig(false);
    }
  };

  const handleCrearBloqueoManual = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreandoManual(true);
    setFeedback(null);
    try {
      await seguridadApi.bloquearManual({
        ip_address: manualIp.trim(),
        identificador: manualIdent.trim() || undefined,
        minutos: Number(manualMinutos) || 60,
        motivo: manualMotivo.trim() || 'Bloqueo preventivo manual desde panel de Seguridad',
      });
      setManualIp('');
      setManualIdent('');
      setManualMotivo('');
      setMostrarFormManual(false);
      setEstadoFiltro('activos');
      setFeedback({ tipo: 'exito', texto: 'Bloqueo manual aplicado inmediatamente.' });
      await cargarBloqueos('activos', busqueda);
    } catch (err: any) {
      setFeedback({
        tipo: 'error',
        texto: err?.response?.data?.error || 'No se pudo aplicar el bloqueo manual.',
      });
    } finally {
      setCreandoManual(false);
    }
  };

  if (loading && !config) {
    return (
      <div className="flex justify-center py-16">
        <LoadingSpinner />
      </div>
    );
  }

  const catalogo = config?.catalogo_paises || [
    { code: 'AR', name: 'Argentina' },
    { code: 'UY', name: 'Uruguay' },
    { code: 'CL', name: 'Chile' },
    { code: 'PY', name: 'Paraguay' },
    { code: 'BO', name: 'Bolivia' },
    { code: 'BR', name: 'Brasil' },
    { code: 'PE', name: 'Perú' },
    { code: 'ES', name: 'España' },
    { code: 'US', name: 'Estados Unidos' },
  ];
  const codigosCatalogo = new Set(catalogo.map((c) => c.code));
  const codigosExtra = (config?.paises_permitidos || []).filter((c) => !codigosCatalogo.has(c));

  return (
    <div className="space-y-6">
      {feedback && (
        <div
          className={`p-4 rounded-xl border text-sm flex items-start gap-3 ${
            feedback.tipo === 'exito'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-red-50 border-red-200 text-red-800'
          }`}
        >
          {feedback.tipo === 'exito' ? (
            <CheckCircle2 className="w-5 h-5 shrink-0 mt-0.5 text-emerald-600" />
          ) : (
            <AlertCircle className="w-5 h-5 shrink-0 mt-0.5 text-red-600" />
          )}
          <span>{feedback.texto}</span>
        </div>
      )}

      {/* Tarjetas de Resumen en Vivo */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card className="p-4 border-l-4 border-l-red-500">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">
                Bloqueos Activos
              </p>
              <p className="text-2xl font-bold text-gray-900 mt-1">{resumen.activos_total}</p>
            </div>
            <ShieldAlert className="w-8 h-8 text-red-500 opacity-80" />
          </div>
          <p className="text-xs text-gray-500 mt-2">
            Celdas vigentes en memoria y PostgreSQL
          </p>
        </Card>

        <Card className="p-4 border-l-4 border-l-amber-500">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">
                Cuentas + IP (Nivel 1)
              </p>
              <p className="text-2xl font-bold text-gray-900 mt-1">{resumen.activos_cuenta_ip}</p>
            </div>
            <Lock className="w-8 h-8 text-amber-500 opacity-80" />
          </div>
          <p className="text-xs text-gray-500 mt-2">
            Aísla la cuenta sin tumbar la IP de oficina
          </p>
        </Card>

        <Card className="p-4 border-l-4 border-l-purple-500">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">
                IPs Baneadas / Honeypot
              </p>
              <p className="text-2xl font-bold text-gray-900 mt-1">
                {resumen.activos_ip_global + resumen.activos_honeypot}
              </p>
            </div>
            <Shield className="w-8 h-8 text-purple-500 opacity-80" />
          </div>
          <p className="text-xs text-gray-500 mt-2">
            Fuerza bruta global ({resumen.activos_ip_global}) · Bots trampa ({resumen.activos_honeypot})
          </p>
        </Card>

        <Card className="p-4 border-l-4 border-l-indigo-500">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">
                Rechazos GeoIP (24 h)
              </p>
              <p className="text-2xl font-bold text-gray-900 mt-1">{resumen.eventos_geoip_24h}</p>
            </div>
            <Globe className="w-8 h-8 text-indigo-500 opacity-80" />
          </div>
          <p className="text-xs text-gray-500 mt-2">
            GeoIP: {config?.geoip_activo ? `Activo (${config.paises_permitidos.join(', ')})` : 'Pausado'}
          </p>
        </Card>
      </div>

      {/* Panel 1: Tabla de IPs y Cuentas Bloqueadas con Desbloqueo en 1 Clic */}
      <Card className="p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold text-gray-900 flex items-center gap-2">
              <ShieldCheck className="w-5 h-5 text-indigo-600" />
              <span>IPs y Cuentas Bloqueadas (Fail2Ban)</span>
            </h2>
            <p className="text-xs text-gray-500 mt-0.5">
              Liberá cualquier dirección IP o cuenta de usuario instantáneamente con un clic.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => setMostrarFormManual((v) => !v)}
              className="flex items-center gap-1.5"
            >
              <Plus className="w-4 h-4" />
              <span>Bloqueo Manual</span>
            </Button>

            {resumen.activos_total > 0 && (
              <Button
                type="button"
                variant="primary"
                size="sm"
                disabled={unblockingAll}
                onClick={handleDesbloquearTodos}
                className="flex items-center gap-1.5 bg-emerald-600 hover:bg-emerald-700 text-white"
              >
                <Unlock className="w-4 h-4" />
                <span>
                  {unblockingAll
                    ? 'Liberando...'
                    : `Desbloquear Todos (${resumen.activos_total})`}
                </span>
              </Button>
            )}

            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => cargarTodo()}
              className="flex items-center gap-1.5"
            >
              <RefreshCw className="w-4 h-4" />
              <span>Actualizar</span>
            </Button>
          </div>
        </div>

        {mostrarFormManual && (
          <form
            onSubmit={handleCrearBloqueoManual}
            className="p-4 bg-slate-50 border border-slate-200 rounded-xl grid grid-cols-1 md:grid-cols-5 gap-3 items-end"
          >
            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">
                Dirección IP *
              </label>
              <Input
                required
                placeholder="Ej: 185.220.101.4"
                value={manualIp}
                onChange={(e: any) => setManualIp(e.target.value)}
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">
                Usuario/Cuenta (opcional)
              </label>
              <Input
                placeholder="Vacío = toda la IP"
                value={manualIdent}
                onChange={(e: any) => setManualIdent(e.target.value)}
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">
                Duración (min)
              </label>
              <Input
                type="number"
                min={1}
                value={manualMinutos}
                onChange={(e: any) => setManualMinutos(Number(e.target.value))}
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-700 mb-1">Motivo</label>
              <Input
                placeholder="Actividad sospechosa"
                value={manualMotivo}
                onChange={(e: any) => setManualMotivo(e.target.value)}
              />
            </div>
            <div className="flex gap-2">
              <Button type="submit" disabled={creandoManual} className="w-full">
                {creandoManual ? 'Bloqueando...' : 'Bloquear'}
              </Button>
            </div>
          </form>
        )}

        {/* Filtros rápidos de tabla */}
        <div className="flex flex-col sm:flex-row justify-between items-stretch sm:items-center gap-3">
          <div className="inline-flex rounded-lg border border-gray-200 p-1 bg-gray-50 text-xs font-medium self-start">
            {(
              [
                { id: 'activos', label: `Activos (${resumen.activos_total})` },
                { id: 'historial', label: 'Historial liberados/expirados' },
                { id: 'todos', label: 'Todos' },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setEstadoFiltro(tab.id)}
                className={`px-3 py-1.5 rounded-md transition-colors cursor-pointer ${
                  estadoFiltro === tab.id
                    ? 'bg-white text-indigo-700 shadow-xs font-semibold'
                    : 'text-gray-600 hover:text-gray-900'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2 max-w-xs w-full">
            <div className="relative flex-1">
              <Input
                placeholder="Buscar IP, usuario o país..."
                value={busqueda}
                onChange={(e: any) => setBusqueda(e.target.value)}
              />
            </div>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => cargarBloqueos(estadoFiltro, busqueda)}
            >
              <Search className="w-4 h-4" />
            </Button>
          </div>
        </div>

        <div className="overflow-x-auto border border-gray-200 rounded-xl">
          <table className="min-w-full divide-y divide-gray-200 text-sm">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase">
                  IP / País
                </th>
                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase">
                  Cuenta Afectada
                </th>
                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase">
                  Nivel / Tipo
                </th>
                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase">
                  Motivo
                </th>
                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase">
                  Estado / Vigencia
                </th>
                <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 uppercase">
                  Acción
                </th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-100">
              {bloqueos.map((item) => (
                <tr key={item.id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3 whitespace-nowrap">
                    <div className="font-mono font-semibold text-gray-900">{item.ip_address}</div>
                    <div className="text-xs text-gray-500">
                      {item.pais_nombre} ({item.pais})
                    </div>
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap">
                    {item.identificador ? (
                      <span className="font-medium text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded-md text-xs">
                        {item.identificador}
                      </span>
                    ) : (
                      <span className="text-xs text-gray-500 italic">Toda la IP</span>
                    )}
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap">
                    <Badge
                      variant={
                        item.tipo === 'HONEYPOT' || item.tipo === 'IP_GLOBAL'
                          ? 'danger'
                          : item.tipo === 'CUENTA_IP'
                          ? 'warning'
                          : 'info'
                      }
                    >
                      {item.tipo_display}
                    </Badge>
                  </td>
                  <td className="px-4 py-3 max-w-xs">
                    <div className="text-xs text-gray-700 truncate" title={item.motivo}>
                      {item.motivo}
                    </div>
                    <div className="text-[11px] text-gray-400">
                      Detectado: {new Date(item.creado_en).toLocaleString('es-AR')}
                    </div>
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap">
                    {item.esta_vigente ? (
                      <div>
                        <Badge variant="danger">Bloqueado ({item.minutos_restantes} min)</Badge>
                        <div className="text-[11px] text-gray-400 mt-0.5">
                          Hasta {new Date(item.expira_en).toLocaleTimeString('es-AR')}
                        </div>
                      </div>
                    ) : (
                      <div>
                        <Badge variant="success">Liberado</Badge>
                        {item.desbloqueado_por_nombre && (
                          <div className="text-[11px] text-gray-500 mt-0.5">
                            Por {item.desbloqueado_por_nombre}
                          </div>
                        )}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap text-right">
                    {item.activo ? (
                      <button
                        type="button"
                        disabled={unblockingId === item.id}
                        onClick={() => handleDesbloquearUno(item)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-600 text-white hover:bg-emerald-700 disabled:opacity-50 transition-colors cursor-pointer shadow-xs"
                      >
                        <Unlock className="w-3.5 h-3.5" />
                        <span>
                          {unblockingId === item.id ? 'Desbloqueando...' : 'Desbloquear'}
                        </span>
                      </button>
                    ) : (
                      <span className="text-xs text-gray-400">Sin bloqueo</span>
                    )}
                  </td>
                </tr>
              ))}

              {bloqueos.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-gray-500 text-sm">
                    {estadoFiltro === 'activos'
                      ? 'No hay ninguna dirección IP ni cuenta bloqueada en este momento.'
                      : 'No se encontraron registros para el filtro seleccionado.'}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Panel 2: Configuración Dinámica de GeoIP Cono Sur y Umbrales Fail2Ban */}
      {config && (
        <form onSubmit={handleGuardarConfiguracion}>
          <Card className="p-6 space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-gray-100 pb-4">
              <div>
                <h2 className="text-lg font-bold text-gray-900 flex items-center gap-2">
                  <Globe className="w-5 h-5 text-indigo-600" />
                  <span>Política Configurable: GeoIP Regional y Fail2Ban</span>
                </h2>
                <p className="text-xs text-gray-500 mt-0.5">
                  Viene activo por defecto para Argentina, Uruguay, Chile, Paraguay y Bolivia, y podés ajustarlo en caliente sin redesplegar.
                </p>
              </div>

              {config.sesion_actual && (
                <div className="px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-700">
                  <span className="font-semibold">Tu sesión actual:</span>{' '}
                  <span className="font-mono">{config.sesion_actual.ip_address}</span> ·{' '}
                  <span>
                    {config.sesion_actual.pais_nombre} ({config.sesion_actual.pais})
                  </span>
                </div>
              )}
            </div>

            {/* Bloque GeoIP */}
            <div className="space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <label className="flex items-center gap-3 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={config.geoip_activo}
                    onChange={(e) => setConfig({ ...config, geoip_activo: e.target.checked })}
                    className="w-4 h-4 rounded text-indigo-600 focus:ring-indigo-500"
                  />
                  <div>
                    <span className="text-sm font-bold text-gray-900">
                      Activar Bloqueo Geográfico (GeoIP Block)
                    </span>
                    <p className="text-xs text-gray-500">
                      Rechaza con HTTP 403 el tráfico proveniente de países fuera de la lista permitida (exime /api/health/ para el monitor de Render).
                    </p>
                  </div>
                </label>

                <button
                  type="button"
                  onClick={handleRestaurarConoSur}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-indigo-700 bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 transition-colors self-start cursor-pointer"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  <span>Restaurar Cono Sur (AR, UY, CL, PY, BO)</span>
                </button>
              </div>

              <div>
                <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wider mb-2">
                  Países Habilitados ({config.paises_permitidos.length})
                </label>
                <div className="flex flex-wrap gap-2">
                  {catalogo.map((pais) => {
                    const activo = config.paises_permitidos.includes(pais.code);
                    const esConoSur = PAISES_CONO_SUR.includes(pais.code);
                    return (
                      <button
                        key={pais.code}
                        type="button"
                        onClick={() => handleTogglePais(pais.code)}
                        className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-all cursor-pointer ${
                          activo
                            ? 'bg-indigo-600 text-white border-indigo-600 shadow-xs'
                            : esConoSur
                            ? 'bg-white text-gray-700 border-indigo-200 hover:bg-indigo-50'
                            : 'bg-gray-50 text-gray-600 border-gray-200 hover:bg-gray-100'
                        }`}
                      >
                        {pais.name} ({pais.code})
                      </button>
                    );
                  })}

                  {codigosExtra.map((code) => (
                    <button
                      key={code}
                      type="button"
                      onClick={() => handleTogglePais(code)}
                      className="px-3 py-1.5 rounded-lg text-xs font-medium border bg-indigo-600 text-white border-indigo-600 shadow-xs cursor-pointer"
                    >
                      {code} ✕
                    </button>
                  ))}
                </div>

                <div className="mt-3 flex items-center gap-2 max-w-xs">
                  <Input
                    placeholder="Otro código ISO (ej: MX)"
                    maxLength={2}
                    value={nuevoCodigoPais}
                    onChange={(e: any) => setNuevoCodigoPais(e.target.value.toUpperCase())}
                  />
                  <Button type="button" variant="secondary" size="sm" onClick={handleAgregarPaisManual}>
                    Agregar
                  </Button>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-gray-700 mb-1">
                  Lista Blanca de IPs / Subredes CIDR (exentas de GeoIP y Fail2Ban)
                </label>
                <textarea
                  rows={2}
                  placeholder="Opcional: una IP o rango CIDR por línea para VPNs corporativas o viajes (ej: 200.55.10.25 o 198.51.100.0/24)"
                  value={config.ips_lista_blanca}
                  onChange={(e) => setConfig({ ...config, ips_lista_blanca: e.target.value })}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-xs font-mono focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            </div>

            {/* Bloque Fail2Ban */}
            <div className="pt-4 border-t border-gray-100 space-y-4">
              <label className="flex items-center gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={config.fail2ban_activo}
                  onChange={(e) => setConfig({ ...config, fail2ban_activo: e.target.checked })}
                  className="w-4 h-4 rounded text-indigo-600 focus:ring-indigo-500"
                />
                <div>
                  <span className="text-sm font-bold text-gray-900">
                    Activar Motor Fail2Ban de 2 Niveles
                  </span>
                  <p className="text-xs text-gray-500">
                    Protege el login sin bloquear a toda una oficina por el error aislado de un compañero, y banea globalmente ataques masivos.
                  </p>
                </div>
              </label>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">
                    Ventana observación (min)
                  </label>
                  <Input
                    type="number"
                    min={1}
                    value={config.ventana_observacion_minutos}
                    onChange={(e: any) =>
                      setConfig({ ...config, ventana_observacion_minutos: Number(e.target.value) })
                    }
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">
                    Máx. fallos Cuenta+IP
                  </label>
                  <Input
                    type="number"
                    min={2}
                    value={config.max_intentos_cuenta}
                    onChange={(e: any) =>
                      setConfig({ ...config, max_intentos_cuenta: Number(e.target.value) })
                    }
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">
                    Bloqueo Cuenta (min)
                  </label>
                  <Input
                    type="number"
                    min={1}
                    value={config.minutos_bloqueo_cuenta}
                    onChange={(e: any) =>
                      setConfig({ ...config, minutos_bloqueo_cuenta: Number(e.target.value) })
                    }
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">
                    Máx. fallos IP Global
                  </label>
                  <Input
                    type="number"
                    min={3}
                    value={config.max_intentos_ip_global}
                    onChange={(e: any) =>
                      setConfig({ ...config, max_intentos_ip_global: Number(e.target.value) })
                    }
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">
                    Bloqueo IP Global (min)
                  </label>
                  <Input
                    type="number"
                    min={1}
                    value={config.minutos_bloqueo_ip}
                    onChange={(e: any) =>
                      setConfig({ ...config, minutos_bloqueo_ip: Number(e.target.value) })
                    }
                  />
                </div>
              </div>

              <label className="flex items-center gap-2.5 cursor-pointer pt-1">
                <input
                  type="checkbox"
                  checked={config.honeypot_activo}
                  onChange={(e) => setConfig({ ...config, honeypot_activo: e.target.checked })}
                  className="w-4 h-4 rounded text-indigo-600 focus:ring-indigo-500"
                />
                <span className="text-xs text-gray-700">
                  <strong>Trampa Honeypot activa:</strong> banear automáticamente por 24 horas a IPs que escaneen rutas maliciosas (<code>/.env</code>, <code>/wp-login.php</code>, <code>/phpmyadmin</code>, <code>/.git/config</code>).
                </span>
              </label>
            </div>

            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-4 border-t border-gray-100">
              <span className="text-[11px] text-gray-400">
                Geolocalización IP local impulsada por DB-IP Country Lite (CC BY 4.0).
              </span>
              <Button
                type="submit"
                disabled={savingConfig}
                className="flex items-center gap-2 self-end"
              >
                <Save className="w-4 h-4" />
                <span>{savingConfig ? 'Guardando...' : 'Guardar Política de Seguridad'}</span>
              </Button>
            </div>
          </Card>
        </form>
      )}
    </div>
  );
};
export default SeguridadPerimetralPanel;
