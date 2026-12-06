import type { HazardResult } from '../types';

interface SafetyBannerProps {
  hazard: HazardResult;
}

/** Safety gate banner showing red block or amber warning guidance. */
export function SafetyBanner({ hazard }: SafetyBannerProps) {
  if (hazard.level === 'none') {
    return null;
  }

  const isBlock = hazard.level === 'block';
  const containerClasses = isBlock
    ? 'border-red-300 bg-red-50 text-red-950'
    : 'border-amber-300 bg-amber-50 text-amber-950';
  const badgeClasses = isBlock
    ? 'bg-red-700 text-white'
    : 'bg-amber-600 text-white';

  return (
    <section
      role="alert"
      aria-live="polite"
      className={`rounded-2xl border-2 p-4 sm:p-5 ${containerClasses}`}
    >
      <div className="flex flex-wrap items-center gap-2.5">
        <span
          className={`inline-flex items-center rounded-full px-3 py-1 text-xs font-bold uppercase tracking-wide ${badgeClasses}`}
        >
          {isBlock ? 'Safety Stop' : 'Safety Caution'}
        </span>
        <h2 className="text-base font-bold sm:text-lg">
          {isBlock
            ? 'DIY upcycling is blocked for this item'
            : 'Please follow extra safety precautions'}
        </h2>
      </div>

      {hazard.messages.length > 0 && (
        <ul className="mt-3 space-y-1.5 text-sm font-medium">
          {hazard.messages.map((message, index) => (
            <li key={`${message}-${index}`} className="flex items-start gap-2">
              <span aria-hidden="true" className="mt-0.5 font-bold">
                •
              </span>
              <span>{message}</span>
            </li>
          ))}
        </ul>
      )}

      {hazard.guidance.length > 0 && (
        <div
          className={`mt-3 rounded-xl border p-3 text-sm ${
            isBlock ? 'border-red-200 bg-white/80' : 'border-amber-200 bg-white/80'
          }`}
        >
          <p className="font-semibold">Recommended guidance</p>
          <ul className="mt-1.5 space-y-1">
            {hazard.guidance.map((tip, index) => (
              <li key={`${tip}-${index}`} className="flex items-start gap-2">
                <span aria-hidden="true">→</span>
                <span>{tip}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {isBlock && (
        <p className="mt-3 text-xs font-medium text-red-800">
          For your safety, DIY making, donation, and selling are disabled for this object. Only
          safe recycling and disposal options are available.
        </p>
      )}
    </section>
  );
}
