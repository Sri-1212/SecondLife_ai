import type { PathName, PathResult } from '../types';
import { PATH_META, formatInrRange } from '../utils/pathMeta';

/** Distinct inline SVG icon per circular path. */
export function PathIcon({ path, className = 'h-6 w-6' }: { path: PathName; className?: string }) {
  switch (path) {
    case 'make':
      return (
        <svg
          className={className}
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76Z" />
        </svg>
      );
    case 'donate':
      return (
        <svg
          className={className}
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z" />
        </svg>
      );
    case 'sell':
      return (
        <svg
          className={className}
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M12 2H2v10l9.29 9.29c.94.94 2.48.94 3.42 0l6.58-6.58c.94-.94.94-2.48 0-3.42L12 2Z" />
          <path d="M7 7h.01" />
        </svg>
      );
    case 'recycle':
      return (
        <svg
          className={className}
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M7 19H4.815a1.83 1.83 0 0 1-1.57-.881 1.785 1.785 0 0 1-.004-1.784L7.196 9.5" />
          <path d="M11 19h8.203a1.83 1.83 0 0 0 1.556-.89 1.784 1.784 0 0 0 0-1.775l-1.226-2.12" />
          <path d="m14 16-3 3 3 3" />
          <path d="M8.293 13.596 7.196 9.5 3.1 10.598" />
          <path d="m9.344 5.811 1.093-1.892A1.83 1.83 0 0 1 11.985 3a1.784 1.784 0 0 1 1.546.888l3.943 6.843" />
          <path d="m13.378 9.633 4.096 1.098 1.097-4.096" />
        </svg>
      );
  }
}

interface PathCardProps {
  pathResult: PathResult;
  isRecommended: boolean;
  onSelect: (path: PathName) => void;
}

/** Card representing one circular path (Make, Donate, Sell, or Recycle) with CPA score and reasons. */
export function PathCard({ pathResult, isRecommended, onSelect }: PathCardProps) {
  const meta = PATH_META[pathResult.path];
  const scorePct = Math.round(Math.max(0, Math.min(1, pathResult.score ?? 0)) * 100);
  const estValueLabel = formatInrRange(pathResult.value_band_inr ?? pathResult.est_value_inr);
  const co2Kg = pathResult.co2e_saved_kg;
  const hasCo2 = typeof co2Kg === 'number' && Number.isFinite(co2Kg);
  const reasons = pathResult.why ?? [];

  return (
    <article
      className={`flex flex-col justify-between rounded-2xl border bg-white p-5 shadow-sm transition ${
        isRecommended
          ? 'border-emerald-600 ring-2 ring-emerald-500/25'
          : 'border-stone-200 hover:border-stone-300'
      }`}
    >
      <div className="space-y-4">
        {/* Header: Icon + Title + Recommended badge */}
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <span
              className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${meta.accentBg} ${meta.accentText}`}
            >
              <PathIcon path={pathResult.path} />
            </span>
            <div>
              <h2 className="text-lg font-bold text-stone-900">{meta.title}</h2>
              <p className="text-xs text-stone-500">{meta.subtitle}</p>
            </div>
          </div>

          {isRecommended && (
            <span className="inline-flex shrink-0 items-center rounded-full border border-emerald-300 bg-emerald-700 px-3 py-1 text-xs font-bold uppercase tracking-wide text-white shadow-xs">
              Recommended
            </span>
          )}
        </div>

        {/* CPA score bar */}
        <div>
          <div className="flex items-center justify-between text-xs">
            <span className="font-semibold text-stone-600">Path fit score</span>
            <span className="font-bold text-stone-900">{scorePct}%</span>
          </div>
          <div
            className="mt-1.5 h-2.5 w-full overflow-hidden rounded-full bg-stone-200"
            role="progressbar"
            aria-valuenow={scorePct}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label={`${meta.title} score ${scorePct} percent`}
          >
            <div
              className={`h-full rounded-full transition-all ${meta.barColor}`}
              style={{ width: `${scorePct}%` }}
            />
          </div>
        </div>

        {/* 2-3 why sentences */}
        {reasons.length > 0 && (
          <ul className="space-y-1.5 text-sm text-stone-700">
            {reasons.slice(0, 3).map((reason, idx) => (
              <li key={`${pathResult.path}-why-${idx}`} className="flex items-start gap-2">
                <span aria-hidden="true" className="mt-0.5 font-bold text-emerald-700">
                  •
                </span>
                <span>{reason}</span>
              </li>
            ))}
          </ul>
        )}

        {/* Value band and CO2 impact */}
        {(estValueLabel || hasCo2) && (
          <div className="space-y-2 rounded-xl border border-stone-200/80 bg-stone-50 p-3">
            {estValueLabel && (
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
                  Estimated value
                </span>
                <span className="text-sm font-bold text-stone-900">
                  {estValueLabel}{' '}
                  <span className="text-[11px] font-normal text-stone-500">(approx.)</span>
                </span>
              </div>
            )}

            {hasCo2 && typeof co2Kg === 'number' && (
              <div>
                <div className="flex items-baseline justify-between gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wide text-emerald-800">
                    CO2 saved
                  </span>
                  <span className="text-sm font-bold text-emerald-900">
                    {co2Kg.toFixed(1)} kg CO2e
                  </span>
                </div>
                {pathResult.co2_basis && (
                  <p className="mt-1 text-[11px] leading-snug text-stone-500">
                    {pathResult.co2_basis}
                  </p>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      <button
        type="button"
        onClick={() => onSelect(pathResult.path)}
        className={`mt-5 inline-flex min-h-[48px] w-full items-center justify-center rounded-xl px-4 py-3 text-sm font-semibold transition active:scale-[0.99] ${
          isRecommended
            ? 'bg-emerald-700 text-white shadow-sm hover:bg-emerald-800'
            : 'border border-stone-300 bg-white text-stone-800 hover:border-emerald-600 hover:bg-emerald-50'
        }`}
      >
        {meta.ctaLabel}
      </button>
    </article>
  );
}
