import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import type { UserRole } from '../types';

interface RoleRouteProps {
  allowedRoles: UserRole[];
  children: ReactNode;
}

/** Requires an authenticated user whose role is included in allowedRoles. */
export function RoleRoute({ allowedRoles, children }: RoleRouteProps) {
  const { isAuthenticated, isLoading, role } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="flex items-center justify-center rounded-2xl border border-stone-200 bg-white p-10 shadow-sm">
        <span
          className="h-7 w-7 animate-spin rounded-full border-4 border-emerald-700 border-t-transparent"
          aria-hidden="true"
        />
        <span className="ml-3 text-sm font-medium text-stone-600">Loading account…</span>
      </div>
    );
  }

  if (!isAuthenticated || !role) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  if (!allowedRoles.includes(role)) {
    const fallbackPath = role === 'partner' ? '/partner' : '/';
    return <Navigate to={fallbackPath} replace />;
  }

  return <>{children}</>;
}
