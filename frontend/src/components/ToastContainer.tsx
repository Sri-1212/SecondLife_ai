import { useToast } from '../context/ToastContext';
import type { ToastVariant } from '../context/ToastContext';

const VARIANT_STYLES: Record<ToastVariant, string> = {
  error: 'border-red-300 bg-red-50 text-red-950',
  warning: 'border-amber-300 bg-amber-50 text-amber-950',
  info: 'border-emerald-300 bg-emerald-50 text-emerald-950',
};

const BADGE_STYLES: Record<ToastVariant, string> = {
  error: 'bg-red-700 text-white',
  warning: 'bg-amber-600 text-white',
  info: 'bg-emerald-700 text-white',
};

/** Fixed mobile-friendly toast stack rendered at the bottom of the viewport. */
export function ToastContainer() {
  const { toasts, dismissToast } = useToast();

  if (toasts.length === 0) {
    return null;
  }

  return (
    <div
      aria-live="assertive"
      aria-label="Notifications"
      className="no-print pointer-events-none fixed inset-x-4 bottom-4 z-50 flex flex-col gap-2 sm:left-auto sm:right-6 sm:bottom-6 sm:w-96"
    >
      {toasts.map((toast) => (
        <div
          key={toast.id}
          role="alert"
          className={`pointer-events-auto flex items-start justify-between gap-3 rounded-2xl border-2 p-3.5 shadow-lg ${VARIANT_STYLES[toast.variant]}`}
        >
          <div className="min-w-0 flex-1 space-y-1">
            {toast.title && (
              <span
                className={`inline-block rounded-full px-2 py-0.5 text-[11px] font-bold uppercase tracking-wide ${BADGE_STYLES[toast.variant]}`}
              >
                {toast.title}
              </span>
            )}
            <p className="text-sm font-medium leading-snug">{toast.message}</p>
          </div>

          <button
            type="button"
            onClick={() => dismissToast(toast.id)}
            aria-label="Dismiss notification"
            className="inline-flex min-h-[36px] min-w-[36px] shrink-0 items-center justify-center rounded-lg text-sm font-bold opacity-75 transition hover:bg-black/5 hover:opacity-100"
          >
            ✕
          </button>
        </div>
      ))}
    </div>
  );
}
