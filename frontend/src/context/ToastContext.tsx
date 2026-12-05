import { createContext, useCallback, useContext, useState } from 'react';
import type { ReactNode } from 'react';
import { toFriendlyError } from '../api';

export type ToastVariant = 'error' | 'warning' | 'info';

export interface ToastItem {
  id: number;
  title?: string;
  message: string;
  variant: ToastVariant;
}

interface ToastContextValue {
  toasts: ToastItem[];
  showToast: (message: string, variant?: ToastVariant, title?: string) => void;
  showErrorToast: (err: unknown, fallback?: string) => void;
  dismissToast: (id: number) => void;
}

const ToastContext = createContext<ToastContextValue | undefined>(undefined);

let nextToastId = 1;

/** Global toast provider for non-blocking network, quota, and upload error alerts. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismissToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const showToast = useCallback(
    (message: string, variant: ToastVariant = 'error', title?: string) => {
      const id = nextToastId++;
      setToasts((prev) => [...prev.slice(-2), { id, title, message, variant }]);
      window.setTimeout(() => {
        setToasts((prev) => prev.filter((item) => item.id !== id));
      }, 6000);
    },
    [],
  );

  const showErrorToast = useCallback(
    (err: unknown, fallback?: string) => {
      const info = toFriendlyError(err, fallback);
      const variant: ToastVariant = info.kind === 'rate_limit' ? 'warning' : 'error';
      showToast(info.message, variant, info.title);
    },
    [showToast],
  );

  return (
    <ToastContext.Provider value={{ toasts, showToast, showErrorToast, dismissToast }}>
      {children}
    </ToastContext.Provider>
  );
}

/** Hook for triggering and dismissing global toast notifications. */
export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error('useToast must be used inside ToastProvider.');
  }
  return ctx;
}
