import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../hooks/useAuth';
import { useBranding } from '../../contexts/BrandingContext';
import { personalApi } from '../../api/personal';
import client from '../../api/client';
import Button from '../../components/ui/Button';
import Input from '../../components/ui/Input';
import { KeyRound, Eye, EyeOff, AlertCircle, ShieldAlert, LogOut } from 'lucide-react';

export default function CambiarClaveInicialPage() {
  const { user, updateUser, logout } = useAuth();
  const { appName } = useBranding();
  const navigate = useNavigate();

  const [passwordActual, setPasswordActual] = useState('');
  const [passwordNuevo, setPasswordNuevo] = useState('');
  const [passwordConfirm, setPasswordConfirm] = useState('');
  const [showActual, setShowActual] = useState(false);
  const [showNuevo, setShowNuevo] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');

    if (passwordNuevo.length < 8) {
      setError('La nueva contraseña debe tener al menos 8 caracteres y no ser puramente numérica.');
      return;
    }
    if (passwordNuevo !== passwordConfirm) {
      setError('La nueva contraseña y su confirmación no coinciden.');
      return;
    }

    setSaving(true);
    try {
      const res = await personalApi.cambiarPassword({
        password_actual: passwordActual,
        password_nuevo: passwordNuevo,
        password_confirm: passwordConfirm,
      });
      if (res.access) {
        localStorage.setItem('access_token', res.access);
        client.defaults.headers.common['Authorization'] = `Bearer ${res.access}`;
      }
      if (res.refresh) {
        localStorage.setItem('refresh_token', res.refresh);
      }
      updateUser({ debe_cambiar_password: false });
      navigate('/', { replace: true });
    } catch (err: any) {
      const msg =
        err.response?.data?.error ||
        err.response?.data?.detail ||
        'No se pudo actualizar la contraseña. Verifique los datos ingresados.';
      setError(msg);
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-100 via-indigo-50 to-blue-100 py-10 px-4">
      <div className="max-w-md w-full bg-white rounded-2xl shadow-xl border border-gray-100 p-8 space-y-6">
        <div className="text-center space-y-2">
          <div className="mx-auto w-14 h-14 bg-amber-100 text-amber-700 rounded-2xl flex items-center justify-center border border-amber-200 shadow-xs">
            <KeyRound className="w-7 h-7" />
          </div>
          <h1 className="text-2xl font-bold text-gray-900">Cambio Obligatorio de Contraseña</h1>
          <p className="text-xs text-gray-500">{appName}</p>
        </div>

        <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-start gap-2.5 leading-relaxed">
          <ShieldAlert className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
          <div>
            Hola <strong>{user?.nombre} {user?.apellido}</strong> ({user?.username || user?.email}). Estás ingresando con una <strong>contraseña temporal de un solo uso</strong>. Define tu contraseña personal definitiva para habilitar el acceso al sistema.
          </div>
        </div>

        {error && (
          <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-start gap-2">
            <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wider mb-1">
              Contraseña Temporal Actual
            </label>
            <div className="relative">
              <Input
                type={showActual ? 'text' : 'password'}
                required
                value={passwordActual}
                onChange={(e: any) => setPasswordActual(e.target.value)}
                placeholder="Contraseña temporal recibida"
                className="pr-10"
              />
              <button
                type="button"
                tabIndex={-1}
                onClick={() => setShowActual(s => !s)}
                className="absolute inset-y-0 right-0 flex items-center pr-3 text-gray-400 hover:text-gray-700 cursor-pointer"
              >
                {showActual ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wider mb-1">
              Nueva Contraseña Personal (mín. 8 caracteres)
            </label>
            <div className="relative">
              <Input
                type={showNuevo ? 'text' : 'password'}
                required
                minLength={8}
                value={passwordNuevo}
                onChange={(e: any) => setPasswordNuevo(e.target.value)}
                placeholder="Ej: MiClaveSegura2026!"
                className="pr-10"
              />
              <button
                type="button"
                tabIndex={-1}
                onClick={() => setShowNuevo(s => !s)}
                className="absolute inset-y-0 right-0 flex items-center pr-3 text-gray-400 hover:text-gray-700 cursor-pointer"
              >
                {showNuevo ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wider mb-1">
              Confirmar Nueva Contraseña
            </label>
            <div className="relative">
              <Input
                type={showConfirm ? 'text' : 'password'}
                required
                minLength={8}
                value={passwordConfirm}
                onChange={(e: any) => setPasswordConfirm(e.target.value)}
                placeholder="Repite la nueva contraseña"
                className="pr-10"
              />
              <button
                type="button"
                tabIndex={-1}
                onClick={() => setShowConfirm(s => !s)}
                className="absolute inset-y-0 right-0 flex items-center pr-3 text-gray-400 hover:text-gray-700 cursor-pointer"
              >
                {showConfirm ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          <Button type="submit" disabled={saving} className="w-full py-2.5 font-semibold">
            {saving ? 'Guardando nueva clave...' : 'Establecer Contraseña e Ingresar'}
          </Button>
        </form>

        <div className="pt-2 border-t border-gray-100 text-center">
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 text-xs text-gray-500 hover:text-gray-800 cursor-pointer"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>Cerrar sesión</span>
          </button>
        </div>
      </div>
    </div>
  );
}
