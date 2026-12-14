import React, { useState, useEffect } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { personalApi } from '../../api/personal';
import { invalidateAppCaches } from '../../api/queryClient';
import { RolPersonal } from '../../types';
import Button from '../../components/ui/Button';
import Input from '../../components/ui/Input';
import Select from '../../components/ui/Select';
import Card from '../../components/ui/Card';
import LoadingSpinner from '../../components/ui/LoadingSpinner';
import { FormField } from '../../components/forms/FormField';
import { KeyRound, Copy, CheckCircle2, AlertCircle, RefreshCw, Mail, UserCheck } from 'lucide-react';

export default function PersonalFormPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const isEditing = !!id;

  const [loading, setLoading] = useState(isEditing);
  const [saving, setSaving] = useState(false);
  const [tokenConfirmacion, setTokenConfirmacion] = useState<string>('');
  const [errorForm, setErrorForm] = useState<string | null>(null);

  const [formData, setFormData] = useState({
    nombre: '',
    apellido: '',
    email: '',
    telefono: '',
    cargo: '',
    rol: RolPersonal.EMPLEADO,
    activo: true,
    username: '',
    password_temporal: '',
    generarClaveAuto: true,
    enviar_email_credenciales: false,
  });

  // Estado para edición de credenciales temporales de miembro existente
  const [tieneUsuario, setTieneUsuario] = useState<boolean>(true);
  const [debeCambiarPwd, setDebeCambiarPwd] = useState<boolean>(false);
  const [generandoClaveEdit, setGenerandoClaveEdit] = useState(false);

  // Modal con credenciales de un solo uso generadas
  const [credencialesModal, setCredencialesModal] = useState<{
    nombreCompleto: string;
    email: string;
    username: string;
    password_temporal: string;
    email_enviado: boolean;
    email_error?: string | null;
  } | null>(null);
  const [copiado, setCopiado] = useState(false);

  useEffect(() => {
    if (isEditing) {
      const fetchPersonal = async () => {
        try {
          const data = await personalApi.getById(id!);
          setFormData(prev => ({
            ...prev,
            nombre: data.nombre || '',
            apellido: data.apellido || '',
            email: data.email || '',
            telefono: data.telefono || '',
            cargo: data.cargo || '',
            rol: data.rol || RolPersonal.EMPLEADO,
            activo: data.activo !== undefined ? data.activo : true,
            username: data.username || '',
          }));
          setTieneUsuario(Boolean(data.tiene_usuario ?? data.user ?? data.username));
          setDebeCambiarPwd(Boolean(data.debe_cambiar_password));
          if (data.token_confirmacion) {
            setTokenConfirmacion(data.token_confirmacion);
          }
        } catch (error) {
          console.error('Error al cargar datos del personal', error);
          setErrorForm('Error al cargar los datos del miembro del personal.');
        } finally {
          setLoading(false);
        }
      };
      fetchPersonal();
    }
  }, [id, isEditing]);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    const target = e.target as HTMLInputElement;
    const value = target.type === 'checkbox' ? target.checked : target.value;
    setFormData(prev => ({ ...prev, [target.name]: value }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorForm(null);

    if (!isEditing && !formData.generarClaveAuto && formData.password_temporal.trim().length < 6) {
      setErrorForm('Si defines una contraseña temporal manual, debe tener al menos 6 caracteres.');
      return;
    }

    setSaving(true);
    try {
      if (isEditing) {
        await personalApi.update(id!, {
          nombre: formData.nombre,
          apellido: formData.apellido,
          email: formData.email,
          telefono: formData.telefono,
          cargo: formData.cargo,
          rol: formData.rol,
          activo: formData.activo,
        });
        invalidateAppCaches(['personal', 'calendario']);
        navigate('/personal');
      } else {
        const payload: any = {
          nombre: formData.nombre.trim(),
          apellido: formData.apellido.trim(),
          email: formData.email.trim(),
          telefono: formData.telefono.trim(),
          cargo: formData.cargo.trim(),
          rol: formData.rol,
          activo: formData.activo,
          enviar_email_credenciales: formData.enviar_email_credenciales,
        };
        if (formData.username.trim()) {
          payload.username = formData.username.trim();
        }
        if (!formData.generarClaveAuto && formData.password_temporal.trim()) {
          payload.password_temporal = formData.password_temporal.trim();
        }

        const creado = await personalApi.create(payload);
        invalidateAppCaches(['personal', 'calendario']);
        if (creado.credenciales_iniciales) {
          setCredencialesModal({
            nombreCompleto: `${creado.nombre} ${creado.apellido}`,
            email: creado.email,
            username: creado.credenciales_iniciales.username,
            password_temporal: creado.credenciales_iniciales.password_temporal,
            email_enviado: creado.credenciales_iniciales.email_enviado,
            email_error: creado.credenciales_iniciales.email_error,
          });
        } else {
          navigate('/personal');
        }
      }
    } catch (error: any) {
      console.error('Error al guardar personal', error);
      const data = error?.response?.data;
      const msg =
        data?.email?.[0] ||
        data?.username?.[0] ||
        data?.password_temporal?.[0] ||
        data?.error ||
        data?.detail ||
        'Error al guardar los datos. Verifique que el correo o usuario no estén duplicados.';
      setErrorForm(String(msg));
    } finally {
      setSaving(false);
    }
  };

  const handleRegenerarClaveTemporal = async () => {
    if (!id) return;
    if (
      !window.confirm(
        `¿Generar una nueva contraseña temporal de un solo uso para ${formData.nombre} ${formData.apellido}? Su contraseña anterior dejará de funcionar y deberá cambiarla al entrar.`
      )
    ) {
      return;
    }
    setGenerandoClaveEdit(true);
    setErrorForm(null);
    try {
      const res = await personalApi.generarClaveTemporal(id, {
        enviar_email: formData.enviar_email_credenciales,
      });
      setTieneUsuario(true);
      setDebeCambiarPwd(true);
      setFormData(prev => ({ ...prev, username: res.username }));
      setCredencialesModal({
        nombreCompleto: `${formData.nombre} ${formData.apellido}`,
        email: formData.email,
        username: res.username,
        password_temporal: res.password_temporal,
        email_enviado: res.email_enviado,
        email_error: res.email_error,
      });
    } catch (err: any) {
      setErrorForm(err?.response?.data?.error || 'No se pudo generar la contraseña temporal.');
    } finally {
      setGenerandoClaveEdit(false);
    }
  };

  const copiarCredenciales = () => {
    if (!credencialesModal) return;
    const texto = `Acceso a Gestor de Proyectos\nURL: ${window.location.origin}/login\nUsuario: ${credencialesModal.username} (o ${credencialesModal.email})\nContraseña temporal (1 solo uso): ${credencialesModal.password_temporal}\n* El sistema solicitará cambiarla al ingresar por primera vez.`;
    navigator.clipboard?.writeText(texto);
    setCopiado(true);
    setTimeout(() => setCopiado(false), 2500);
  };

  if (loading) {
    return <div className="flex justify-center p-8"><LoadingSpinner /></div>;
  }

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">{isEditing ? 'Editar' : 'Nuevo'} Miembro del Personal</h1>
          <p className="text-sm text-gray-500 mt-1">
            Gestión de usuarios y profesionales (RRHH, Gerencia y Empleados).
          </p>
        </div>
      </div>

      {errorForm && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-sm flex items-start gap-2.5">
          <AlertCircle className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
          <span>{errorForm}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-6">
        <Card className="p-6">
          <h2 className="text-lg font-semibold mb-4 border-b pb-2 text-gray-800">Datos Personales y Laborales</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <FormField label="Nombre">
              <Input
                name="nombre"
                value={formData.nombre}
                onChange={handleChange}
                placeholder="Nombre de pila"
                required
              />
            </FormField>

            <FormField label="Apellido">
              <Input
                name="apellido"
                value={formData.apellido}
                onChange={handleChange}
                placeholder="Apellido"
                required
              />
            </FormField>

            <FormField label="Email Laboral">
              <Input
                type="email"
                name="email"
                value={formData.email}
                onChange={handleChange}
                placeholder="correo@empresa.com"
                required
              />
            </FormField>

            <FormField label="Teléfono">
              <Input
                name="telefono"
                value={formData.telefono}
                onChange={handleChange}
                placeholder="+54 9 11 ..."
              />
            </FormField>

            <FormField label="Cargo / Puesto">
              <Input
                name="cargo"
                value={formData.cargo}
                onChange={handleChange}
                placeholder="Ej: Desarrollador Backend Senior"
                required
              />
            </FormField>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Rol en el Sistema <span className="text-red-500">*</span>
              </label>
              <Select
                name="rol"
                value={formData.rol}
                onChange={handleChange}
                options={[
                  { value: RolPersonal.EMPLEADO, label: 'Empleado (Tareas y Proyectos)' },
                  { value: RolPersonal.RRHH, label: 'Recursos Humanos (Gestión total)' },
                  { value: RolPersonal.GERENTE, label: 'Gerente (Tablero de indicadores)' }
                ]}
                required
              />
            </div>

            <div className="md:col-span-2 flex items-center pt-2">
              <label className="flex items-center cursor-pointer">
                <input
                  type="checkbox"
                  name="activo"
                  checked={formData.activo}
                  onChange={handleChange}
                  className="h-4 w-4 text-primary-600 focus:ring-primary-500 border-gray-300 rounded mr-2"
                />
                <span className="text-sm font-medium text-gray-700">Personal en activo (habilitado para iniciar sesión)</span>
              </label>
            </div>
          </div>
        </Card>

        {/* Credenciales de Acceso y Contraseña Temporal de 1 solo uso */}
        <Card className="p-6 space-y-4">
          <div className="flex items-center justify-between border-b pb-2">
            <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2">
              <KeyRound className="w-5 h-5 text-indigo-600" />
              <span>Credenciales de Acceso (Primer Ingreso)</span>
            </h2>
            {isEditing && tieneUsuario && (
              <span className="text-xs px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold">
                Usuario: {formData.username}
              </span>
            )}
          </div>

          {!isEditing ? (
            <div className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <FormField label="Nombre de Usuario (Opcional)">
                  <Input
                    name="username"
                    value={formData.username}
                    onChange={handleChange}
                    placeholder="Si se deja vacío, se genera (ej: nombre.apellido)"
                  />
                </FormField>

                <div className="flex flex-col justify-center pt-2">
                  <label className="flex items-center cursor-pointer text-sm font-medium text-gray-700">
                    <input
                      type="checkbox"
                      name="generarClaveAuto"
                      checked={formData.generarClaveAuto}
                      onChange={handleChange}
                      className="h-4 w-4 text-indigo-600 border-gray-300 rounded mr-2"
                    />
                    <span>Generar contraseña temporal aleatoria (recomendado)</span>
                  </label>
                </div>
              </div>

              {!formData.generarClaveAuto && (
                <FormField label="Contraseña Temporal de Primer Uso (mín. 6 caracteres)">
                  <Input
                    type="text"
                    name="password_temporal"
                    value={formData.password_temporal}
                    onChange={handleChange}
                    minLength={6}
                    required={!formData.generarClaveAuto}
                    placeholder="Clave temporal que deberá cambiar al ingresar"
                    className="font-mono"
                  />
                </FormField>
              )}

              <label className="flex items-center cursor-pointer text-xs text-gray-700 pt-1">
                <input
                  type="checkbox"
                  name="enviar_email_credenciales"
                  checked={formData.enviar_email_credenciales}
                  onChange={handleChange}
                  className="h-4 w-4 text-indigo-600 border-gray-300 rounded mr-2"
                />
                <span className="flex items-center gap-1.5">
                  <Mail className="w-3.5 h-3.5 text-indigo-500" />
                  Intentar enviar usuario y contraseña temporal por email al registrar
                </span>
              </label>

              <div className="p-3 bg-indigo-50 border border-indigo-200 rounded-lg text-xs text-indigo-900">
                Al registrarse el miembro, se crea automáticamente su cuenta con una <strong>contraseña temporal de un solo uso</strong>. Cuando ingrese por primera vez, el sistema le exigirá cambiarla antes de acceder a sus proyectos o tareas.
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              {!tieneUsuario && (
                <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg text-xs text-amber-900">
                  Este miembro fue registrado sin usuario de acceso. Presiona el botón inferior para crearle su usuario y una contraseña temporal de primer ingreso.
                </div>
              )}
              {debeCambiarPwd && (
                <div className="p-3 bg-blue-50 border border-blue-200 rounded-lg text-xs text-blue-900">
                  El usuario tiene pendiente el cambio obligatorio de contraseña en su próximo inicio de sesión.
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3">
                <label className="flex items-center cursor-pointer text-xs text-gray-700">
                  <input
                    type="checkbox"
                    name="enviar_email_credenciales"
                    checked={formData.enviar_email_credenciales}
                    onChange={handleChange}
                    className="h-4 w-4 text-indigo-600 border-gray-300 rounded mr-2"
                  />
                  <span>Enviar clave temporal por email si el correo está configurado</span>
                </label>

                <Button
                  type="button"
                  variant="secondary"
                  disabled={generandoClaveEdit}
                  onClick={handleRegenerarClaveTemporal}
                  className="flex items-center gap-1.5 text-xs"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${generandoClaveEdit ? 'animate-spin' : ''}`} />
                  <span>
                    {tieneUsuario ? 'Generar Nueva Clave Temporal (1 uso)' : 'Crear Usuario y Clave Temporal'}
                  </span>
                </Button>
              </div>
            </div>
          )}

          {isEditing && tokenConfirmacion && (
            <div className="mt-4 pt-4 border-t bg-gray-50 p-3 rounded-md">
              <h3 className="text-xs font-semibold uppercase text-gray-500 mb-1">Token de Confirmación de Tareas:</h3>
              <code className="text-xs text-primary-700 break-all select-all font-mono">
                {tokenConfirmacion}
              </code>
            </div>
          )}
        </Card>

        <div className="flex justify-end gap-4">
          <Button type="button" onClick={() => navigate('/personal')} variant="secondary">
            Cancelar
          </Button>
          <Button type="submit" variant="primary" disabled={saving}>
            {saving ? 'Guardando...' : (isEditing ? 'Guardar Cambios' : 'Registrar Miembro y Crear Acceso')}
          </Button>
        </div>
      </form>

      {/* Modal de Credenciales Iniciales de Un Solo Uso */}
      {credencialesModal && (
        <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl shadow-2xl max-w-md w-full p-6 space-y-5 border border-gray-100">
            <div className="flex items-center gap-3">
              <div className="w-11 h-11 rounded-xl bg-emerald-100 text-emerald-700 flex items-center justify-center shrink-0">
                <UserCheck className="w-6 h-6" />
              </div>
              <div>
                <h3 className="text-lg font-bold text-gray-900">Acceso Creado Correctamente</h3>
                <p className="text-xs text-gray-500">{credencialesModal.nombreCompleto}</p>
              </div>
            </div>

            <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-2 text-sm">
              <div className="flex justify-between items-center">
                <span className="text-gray-500 text-xs">Usuario de acceso:</span>
                <code className="font-mono font-bold text-indigo-700 bg-white px-2 py-0.5 rounded border">
                  {credencialesModal.username}
                </code>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-gray-500 text-xs">Email alternativo:</span>
                <span className="font-mono text-xs text-gray-700">{credencialesModal.email}</span>
              </div>
              <div className="flex justify-between items-center pt-1 border-t border-slate-200">
                <span className="text-gray-500 text-xs">Contraseña temporal (1 uso):</span>
                <code className="font-mono font-bold text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded border border-emerald-200 select-all">
                  {credencialesModal.password_temporal}
                </code>
              </div>
            </div>

            <div className="text-xs text-amber-800 bg-amber-50 border border-amber-200 p-3 rounded-lg leading-relaxed">
              Esta contraseña solo se muestra ahora por seguridad. Al iniciar sesión por primera vez, el sistema exigirá cambiarla obligatoriamente.
            </div>

            {formData.enviar_email_credenciales && (
              <div
                className={`text-xs p-2.5 rounded-lg border flex items-start gap-2 ${
                  credencialesModal.email_enviado
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : 'bg-rose-50 border-rose-200 text-rose-800'
                }`}
              >
                {credencialesModal.email_enviado ? (
                  <>
                    <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
                    <span>Se enviaron las credenciales por correo electrónico a {credencialesModal.email}.</span>
                  </>
                ) : (
                  <>
                    <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                    <span>
                      No se pudo enviar el correo ({credencialesModal.email_error || 'Sin configuración SMTP/API activa'}). Copia las credenciales manualmente.
                    </span>
                  </>
                )}
              </div>
            )}

            <div className="flex flex-col sm:flex-row gap-2.5 pt-2">
              <Button type="button" variant="secondary" onClick={copiarCredenciales} className="flex-1 flex items-center justify-center gap-1.5">
                <Copy className="w-4 h-4" />
                <span>{copiado ? '¡Copiado!' : 'Copiar Credenciales'}</span>
              </Button>
              <Button
                type="button"
                variant="primary"
                onClick={() => {
                  setCredencialesModal(null);
                  navigate('/personal');
                }}
                className="flex-1"
              >
                Finalizar e Ir a Personal
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
