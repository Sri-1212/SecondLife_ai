import { Link } from 'react-router-dom';
import type { ApiErrorKind } from '../api';

interface ErrorStateProps {
  title: string;
  message: string;
  kind?: ApiErrorKind;
  variant?: 'banner' | 'screen';
  onRetry?: () => void;
  backTo?: string;
  backLabel?: string;
}

function getHint(kind: ApiErrorKind | undefined): string | null {
  switch (kind) {
    case 'network':
      return 'Check that the backend API is running on port 8000 and your device is online.';
    case 'rate_limit':
      return 'Wait about a minute before trying again so the AI quota resets.';
    case 'invalid_image':
      return 'Only JPEG, PNG, or WebP photos up to 8 MB are supported.';
    default:
      return null;
  }
}

/** Friendly inline banner or full error screen for network, quota, and upload errors. */
export function ErrorState({
  title,
  message,
  kind,
  variant = 'banner',
  onRetry,
  backTo,
  backLabel = '← Go back',
}: ErrorStateProps) {
  const isWarning = kind === 'rate_limit';
  const boxStyle = isWarning
    ? 'border-amber-300 bg-amber-50 text-amber-950'
    : 'border-red-200 bg-red-50 text-red-950';
  const badgeStyle = isWarning ? 'bg-amber-600 text-white' : 'bg-red-700 text-white';
  const hint = getHint(kind);

  if (variant === 'screen') {
    return (
      <section
        role="alert"
        className={`rounded-2xl border-2 p-6 shadow-sm ${boxStyle}`}
      >
        <span
          className={`inline-flex items-center rounded-full px-3 py-1 text-xs font-bold uppercase tracking-wide ${badgeStyle}`}
        >
          {title}
        </span>
        <p className="mt-3 text-base font-semibold leading-snug">{message}</p>
        {hint && <p className="mt-1.5 text-sm opacity-85">{hint}</p>}

        {(onRetry || backTo) && (
          <div className="mt-5 flex flex-wrap gap-3">
            {onRetry && (
              <button
                type="button"
                onClick={onRetry}
                className="inline-flex min-h-[44px] items-center rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-emerald-800"
              >
                Try again
              </button>
            )}
            {backTo && (
              <Link
                to={backTo}
                className="inline-flex min-h-[44px] items-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-stone-700 hover:bg-stone-50"
              >
                {backLabel}
              </Link>
            )}
          </div>
        )}
      </section>
    );
  }

  return (
    <div role="alert" className={`rounded-xl border px-4 py-3 text-sm ${boxStyle}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="space-y-0.5">
          <p className="font-bold">{title}</p>
          <p className="font-medium">{message}</p>
          {hint && <p className="text-xs opacity-85">{hint}</p>}
        </div>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex min-h-[38px] shrink-0 items-center rounded-lg border border-current/25 bg-white/80 px-3 py-1.5 text-xs font-semibold hover:bg-white"
          >
            Try again
          </button>
        )}
      </div>
    </div>
  );
}
