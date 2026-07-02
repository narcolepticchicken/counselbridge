import { HashRouter, Routes, Route, Navigate } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useAuthStore } from '@/lib/store';
import { Layout } from '@/components/Layout';
import { Login } from '@/pages/Login';
import { Dashboard } from '@/pages/Dashboard';
import { ReviewQueue } from '@/pages/ReviewQueue';
import { ReviewDetail } from '@/pages/ReviewDetail';
import { Clients } from '@/pages/Clients';
import { Documents } from '@/pages/Documents';
import { AuditLog } from '@/pages/AuditLog';
import { EvalDashboard } from '@/pages/EvalDashboard';
import { SettingsPage } from '@/pages/Settings';
import { AgentControlPlane } from '@/pages/AgentControlPlane';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5 * 60 * 1000,
      retry: 1,
    },
  },
});

function PrivateRoute({ children }: { children: React.ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  return isAuthenticated ? <Layout>{children}</Layout> : <Navigate to="/login" replace />;
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        path="/"
        element={
          <PrivateRoute>
            <Dashboard />
          </PrivateRoute>
        }
      />
      <Route
        path="/review-queue"
        element={
          <PrivateRoute>
            <ReviewQueue />
          </PrivateRoute>
        }
      />
      <Route
        path="/review/:id"
        element={
          <PrivateRoute>
            <ReviewDetail />
          </PrivateRoute>
        }
      />
      <Route
        path="/clients"
        element={
          <PrivateRoute>
            <Clients />
          </PrivateRoute>
        }
      />
      <Route
        path="/documents"
        element={
          <PrivateRoute>
            <Documents />
          </PrivateRoute>
        }
      />
      <Route
        path="/audit-log"
        element={
          <PrivateRoute>
            <AuditLog />
          </PrivateRoute>
        }
      />
      <Route
        path="/evaluations"
        element={
          <PrivateRoute>
            <EvalDashboard />
          </PrivateRoute>
        }
      />
      <Route
        path="/control-plane"
        element={
          <PrivateRoute>
            <AgentControlPlane />
          </PrivateRoute>
        }
      />
      <Route
        path="/settings"
        element={
          <PrivateRoute>
            <SettingsPage />
          </PrivateRoute>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <HashRouter>
        <AppRoutes />
      </HashRouter>
    </QueryClientProvider>
  );
}
