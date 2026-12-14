import { lazy, Suspense, useContext } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, AuthContext } from './contexts/AuthContext';
import { ThemeProvider } from './contexts/ThemeContext';
import { BrandingProvider } from './contexts/BrandingContext';
import { ProtectedRoute } from './components/layout/ProtectedRoute';
import { MainLayout } from './components/layout/MainLayout';
import { RolPersonal } from './types';
import { ErrorBoundary } from './components/layout/ErrorBoundary';
import LoadingSpinner from './components/ui/LoadingSpinner';

// Pages (code-split per route; LoginPage stays eager for immediate first paint)
import LoginPage from './pages/auth/LoginPage';
const ActivarCuentaPage = lazy(() => import('./pages/auth/ActivarCuentaPage'));
const CambiarClaveInicialPage = lazy(() => import('./pages/auth/CambiarClaveInicialPage'));
const EmpresasListPage = lazy(() => import('./pages/empresas/EmpresasListPage'));
const EmpresaFormPage = lazy(() => import('./pages/empresas/EmpresaFormPage'));
const PersonalListPage = lazy(() => import('./pages/personal/PersonalListPage'));
const PersonalFormPage = lazy(() => import('./pages/personal/PersonalFormPage'));
const ProyectosListPage = lazy(() => import('./pages/proyectos/ProyectosListPage'));
const ProyectoFormPage = lazy(() => import('./pages/proyectos/ProyectoFormPage'));
const ProyectoDetallePage = lazy(() => import('./pages/proyectos/ProyectoDetallePage'));
const IndicadoresPage = lazy(() => import('./pages/indicadores/IndicadoresPage'));
const TareasListPage = lazy(() => import('./pages/tareas/TareasListPage'));
const TareaFormPage = lazy(() => import('./pages/tareas/TareaFormPage'));
const TareaConfirmacionPage = lazy(() => import('./pages/tareas/TareaConfirmacionPage'));
const ReunionesListPage = lazy(() => import('./pages/reuniones/ReunionesListPage'));
const ReunionFormPage = lazy(() => import('./pages/reuniones/ReunionFormPage'));
const FinanciacionListPage = lazy(() => import('./pages/financiacion/FinanciacionListPage'));
const FinanciacionFormPage = lazy(() => import('./pages/financiacion/FinanciacionFormPage'));
const DashboardPage = lazy(() => import('./pages/dashboard/DashboardPage'));
const NotFoundPage = lazy(() => import('./pages/NotFoundPage'));
const AuditoriaPage = lazy(() => import('./pages/auditoria/AuditoriaPage'));
const ReunionesCalendarPage = lazy(() => import('./pages/reuniones/ReunionesCalendarPage'));
const ConfiguracionPage = lazy(() => import('./pages/configuracion/ConfiguracionPage'));
const ProyectoKanbanPage = lazy(() => import('./pages/proyectos/ProyectoKanbanPage'));

const RootRedirect = () => {
  const { user } = useContext(AuthContext)!;
  if (!user) return <Navigate to="/login" replace />;
  if (user.rol === RolPersonal.RRHH) return <Navigate to="/empresas" replace />;
  if (user.rol === RolPersonal.GERENTE) return <Navigate to="/tablero" replace />;
  if (user.rol === RolPersonal.EMPLEADO) return <Navigate to="/proyectos" replace />;
  return <Navigate to="/login" replace />;
};

function AppRoutes() {
  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center min-h-[60vh]">
          <LoadingSpinner />
        </div>
      }
    >
      <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/activar-cuenta" element={<ActivarCuentaPage />} />
      <Route path="/tareas/confirmar/:id" element={<TareaConfirmacionPage />} />
      <Route path="/tareas/:id/confirmar" element={<TareaConfirmacionPage />} />

      <Route element={<ProtectedRoute />}>
        <Route path="/cambiar-clave-inicial" element={<CambiarClaveInicialPage />} />
        <Route element={<MainLayout />}>
          <Route path="/" element={<RootRedirect />} />
          
          <Route element={<ProtectedRoute allowedRoles={[RolPersonal.GERENTE]} />}>
            <Route path="/tablero" element={<DashboardPage />} />
          </Route>

          {/* Rutas de trabajo accesibles para todo el personal (RRHH, GERENTE, EMPLEADO) */}
          <Route element={<ProtectedRoute allowedRoles={[RolPersonal.RRHH, RolPersonal.GERENTE, RolPersonal.EMPLEADO]} />}>
            <Route path="/proyectos" element={<ProyectosListPage />} />
            <Route path="/proyectos/:id" element={<ProyectoDetallePage />} />
            <Route path="/proyectos/:id/kanban" element={<ProyectoKanbanPage />} />
            <Route path="/indicadores" element={<IndicadoresPage />} />
            <Route path="/reuniones" element={<ReunionesListPage />} />
            <Route path="/reuniones/nueva" element={<ReunionFormPage />} />
            <Route path="/reuniones/:id/editar" element={<ReunionFormPage />} />
            <Route path="/calendario" element={<ReunionesCalendarPage />} />
            <Route path="/reuniones/calendario" element={<ReunionesCalendarPage />} />
            <Route path="/tareas" element={<TareasListPage />} />
            <Route path="/tareas/nueva" element={<TareaFormPage />} />
            <Route path="/tareas/:id/editar" element={<TareaFormPage />} />
            <Route path="/configuracion" element={<ConfiguracionPage />} />
          </Route>

          {/* Rutas directivas y administrativas (RRHH y GERENTE) */}
          <Route element={<ProtectedRoute allowedRoles={[RolPersonal.RRHH, RolPersonal.GERENTE]} />}>
            <Route path="/empresas" element={<EmpresasListPage />} />
            <Route path="/financiacion" element={<FinanciacionListPage />} />
            <Route path="/configuracion/email" element={<Navigate to="/configuracion?tab=correo" replace />} />
          </Route>

          <Route element={<ProtectedRoute allowedRoles={[RolPersonal.RRHH]} />}>
            <Route path="/empresas/nueva" element={<EmpresaFormPage />} />
            <Route path="/empresas/:id/editar" element={<EmpresaFormPage />} />
            
            <Route path="/personal" element={<PersonalListPage />} />
            <Route path="/personal/nuevo" element={<PersonalFormPage />} />
            <Route path="/personal/:id/editar" element={<PersonalFormPage />} />
            
            <Route path="/proyectos/nuevo" element={<ProyectoFormPage />} />
            <Route path="/proyectos/:id/editar" element={<ProyectoFormPage />} />
            
            <Route path="/financiacion/nueva" element={<FinanciacionFormPage />} />
            <Route path="/financiacion/:id/editar" element={<FinanciacionFormPage />} />
            
            <Route path="/auditoria" element={<AuditoriaPage />} />
          </Route>

          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Route>
      </Routes>
    </Suspense>
  );
}

function App() {
  return (
    <ErrorBoundary>
      <AuthProvider>
        <ThemeProvider>
          <BrandingProvider>
            <Router>
              <AppRoutes />
            </Router>
          </BrandingProvider>
        </ThemeProvider>
      </AuthProvider>
    </ErrorBoundary>
  );
}

export default App;
