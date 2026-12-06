import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

interface ProtectedRouteProps {
  children: ReactNode;
}

/** Redirects unauthenticated users to /login while preserving intended path. */
export function ProtectedRoute({ children }: ProtectedRouteProps) {
  const { isAuthenticated, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="flex items-center justify-center rounded-2xl border border-stone-200 bg-white p-10 shadow-sm">
        <span
          className="h-7 w-7 animate-spin rounded-full border-4 border-emerald-700 border-t-transparent"
          aria-hidden="true"
        />
        <span className="ml-3 text-sm font-medium text-stone-600">Checking session…</span>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  return <>{children}</>;
}
