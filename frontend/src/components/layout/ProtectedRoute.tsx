import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../../hooks/useAuth';
import { RolPersonal } from '../../types';

interface ProtectedRouteProps {
  allowedRoles?: RolPersonal[];
}

export const ProtectedRoute = ({ allowedRoles }: ProtectedRouteProps) => {
  const { isAuthenticated, user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return <div>Cargando...</div>;
  }

  if (!isAuthenticated || !user) {
    return <Navigate to="/login" replace />;
  }

  const enRutaCambioInicial = location.pathname === '/cambiar-clave-inicial';
  if (user.debe_cambiar_password && !enRutaCambioInicial) {
    return <Navigate to="/cambiar-clave-inicial" replace />;
  }
  if (!user.debe_cambiar_password && enRutaCambioInicial) {
    return <Navigate to="/" replace />;
  }

  if (allowedRoles && !allowedRoles.includes(user.rol)) {
    return <Navigate to="/403" replace />;
  }

  return <Outlet />;
};
