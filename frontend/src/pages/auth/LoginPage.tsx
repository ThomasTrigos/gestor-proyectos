import React, { useState, useEffect, useCallback } from 'react';
import { useAuth } from '../../hooks/useAuth';
import { useBranding } from '../../contexts/BrandingContext';
import { useNavigate } from 'react-router-dom';
import { Button } from '../../components/ui/Button';
import { Input } from '../../components/ui/Input';
import { FormField } from '../../components/forms/FormField';
import { Lock, AlertCircle, Eye, EyeOff, AlertTriangle, CheckCircle2, Loader2, RefreshCw } from 'lucide-react';
import client from '../../api/client';
import { API_URL } from '../../utils/constants';

type ServerStatus = 'checking' | 'waking' | 'online' | 'offline';

export default function LoginPage() {
  const [identificador, setIdentificador] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [capsLockOn, setCapsLockOn] = useState(false);
  const [serverStatus, setServerStatus] = useState<ServerStatus>('checking');
  const [error, setError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const { login } = useAuth();
  const { appName, appLogo } = useBranding();
  const navigate = useNavigate();

  const checkServerHealth = useCallback(async () => {
    setServerStatus('checking');
    const wakingTimer = window.setTimeout(() => {
      setServerStatus((prev) => (prev === 'checking' ? 'waking' : prev));
    }, 1500);

    try {
      await client.get('/health/', { timeout: 65000 });
      setServerStatus('online');
    } catch {
      setServerStatus('offline');
    } finally {
      window.clearTimeout(wakingTimer);
    }
  }, []);

  useEffect(() => {
    // Pre-despierta el contenedor de Render y Neon mientras el usuario escribe sus credenciales
    checkServerHealth();
  }, [checkServerHealth]);

  const handleCapsLockCheck = (e: React.KeyboardEvent<HTMLInputElement> | React.MouseEvent<HTMLInputElement>) => {
    if (typeof e.getModifierState === 'function') {
      setCapsLockOn(e.getModifierState('CapsLock'));
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setIsSubmitting(true);
    try {
      await login({ identificador: identificador.trim(), password });
      setServerStatus('online');
      navigate('/');
    } catch (err: any) {
      if (!err?.response) {
        const isTimeout = err?.code === 'ECONNABORTED' || String(err?.message || '').toLowerCase().includes('timeout');
        if (isTimeout) {
          setError('El servidor estaba en reposo y tardó más de lo habitual en despertar. Espere unos segundos y presione "Ingresar al Sistema" nuevamente.');
        } else {
          setError(`No se pudo conectar con el servidor (${API_URL}). Si está en plan gratuito de Render, aguarde unos segundos mientras inicia.`);
        }
        checkServerHealth();
      } else if (err.response.status === 401) {
        setServerStatus('online');
        setError(
          err.response.data?.error ||
          err.response.data?.detail ||
          'Credenciales inválidas. Verifique el usuario/email y la contraseña.'
        );
      } else if (err.response.status === 403 || err.response.status === 429) {
        setServerStatus('online');
        setError(
          err.response.data?.error ||
          err.response.data?.detail ||
          'Demasiados intentos de inicio de sesión seguidos. Aguarde unos minutos e intente nuevamente.'
        );
      } else {
        setError(
          `Error del servidor (${err.response.status}): ${
            err.response.data?.error || err.response.data?.detail || err.message
          }`
        );
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-100 via-blue-50 to-indigo-100 py-12 px-4 sm:px-6 lg:px-8">
      <div className="max-w-md w-full space-y-6 bg-white p-8 rounded-2xl shadow-xl border border-gray-100">
        <div className="text-center">
          {appLogo ? (
            <div className="mx-auto w-16 h-16 rounded-2xl flex items-center justify-center bg-white shadow-lg shadow-indigo-100 border border-gray-100 mb-4 p-2">
              <img src={appLogo} alt="Logo" className="w-full h-full object-contain" />
            </div>
          ) : (
            <div className="mx-auto w-14 h-14 bg-indigo-600 rounded-xl flex items-center justify-center text-white shadow-lg shadow-indigo-200 mb-4">
              <Lock className="w-7 h-7" />
            </div>
          )}
          <h2 className="text-2xl font-black text-gray-900 tracking-tight">{appName}</h2>
          <p className="text-sm text-gray-500 mt-1">Ingrese con su usuario o correo electrónico</p>

          <div className="mt-3 flex items-center justify-center">
            {serverStatus === 'online' && (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
                <CheckCircle2 className="w-3.5 h-3.5" />
                Servidor en línea
              </span>
            )}
            {serverStatus === 'checking' && (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-slate-50 text-slate-600 border border-slate-200">
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                Verificando servidor...
              </span>
            )}
            {serverStatus === 'waking' && (
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-amber-50 text-amber-800 border border-amber-200">
                <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" />
                Despertando servidor tras inactividad (~40 s)...
              </span>
            )}
            {serverStatus === 'offline' && (
              <button
                type="button"
                onClick={checkServerHealth}
                className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-red-50 text-red-700 border border-red-200 hover:bg-red-100 transition-colors cursor-pointer"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                Servidor sin respuesta — Reintentar conexión
              </button>
            )}
          </div>
        </div>

        {error && (
          <div className="flex items-start gap-2 p-3 bg-red-50 border border-red-200 text-red-700 text-sm rounded-lg">
            <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        {capsLockOn && (
          <div className="flex items-start gap-2 p-2.5 bg-amber-50 border border-amber-200 text-amber-800 text-xs rounded-lg">
            <AlertTriangle className="w-4 h-4 flex-shrink-0 mt-0.5" />
            <span>
              <strong>Bloq Mayús activado:</strong> la contraseña distingue entre mayúsculas y minúsculas.
            </span>
          </div>
        )}

        <form className="space-y-4" onSubmit={handleSubmit}>
          <FormField label="Usuario o Correo Electrónico">
            <div className="relative">
              <Input
                type="text"
                required
                autoComplete="username"
                autoCapitalize="none"
                autoCorrect="off"
                spellCheck={false}
                placeholder="Ej: admin, rrhh, gerente, pedro.dev"
                value={identificador}
                onKeyDown={handleCapsLockCheck}
                onKeyUp={handleCapsLockCheck}
                onClick={handleCapsLockCheck}
                onChange={(e: any) => {
                  setIdentificador(e.target.value);
                  if (error) setError('');
                }}
              />
            </div>
          </FormField>

          <FormField label="Contraseña">
            <div className="relative">
              <Input
                type={showPassword ? 'text' : 'password'}
                required
                autoComplete="current-password"
                placeholder="••••••••"
                className="pr-10"
                value={password}
                onKeyDown={handleCapsLockCheck}
                onKeyUp={handleCapsLockCheck}
                onClick={handleCapsLockCheck}
                onChange={(e: any) => {
                  setPassword(e.target.value);
                  if (error) setError('');
                }}
              />
              <button
                type="button"
                tabIndex={-1}
                onClick={() => setShowPassword((prev) => !prev)}
                title={showPassword ? 'Ocultar contraseña' : 'Ver contraseña escrita'}
                aria-label={showPassword ? 'Ocultar contraseña' : 'Ver contraseña escrita'}
                className="absolute inset-y-0 right-0 flex items-center pr-3 text-gray-400 hover:text-gray-700 transition-colors cursor-pointer"
              >
                {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </FormField>

          <Button
            type="submit"
            className="w-full py-2.5 text-base font-semibold shadow-md shadow-indigo-200 hover:shadow-indigo-300 transition-all cursor-pointer"
            disabled={isSubmitting}
          >
            {isSubmitting ? 'Iniciando sesión...' : 'Ingresar al Sistema'}
          </Button>
        </form>
      </div>
    </div>
  );
}

