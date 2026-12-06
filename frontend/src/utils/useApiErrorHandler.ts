import { useCallback } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { ApiError, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

/** Handles API errors uniformly: 401 logs out & redirects to /login; 403/409/others show readable toasts. */
export function useApiErrorHandler() {
  const navigate = useNavigate();
  const location = useLocation();
  const { logout } = useAuth();
  const { showErrorToast, showToast } = useToast();

  return useCallback(
    (err: unknown, fallback: string): FriendlyErrorInfo => {
      if (err instanceof ApiError && err.status === 401) {
        logout();
        showToast('Your session has expired. Please sign in again.', 'error', 'Sign in required');
        navigate('/login', { state: { from: location.pathname }, replace: true });
        return toFriendlyError(err, fallback);
      }

      const info = toFriendlyError(err, fallback);
      showErrorToast(err, fallback);
      return info;
    },
    [logout, navigate, location.pathname, showErrorToast, showToast],
  );
}
