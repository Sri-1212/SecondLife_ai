import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { getHistory, getImpact } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { useAppState } from '../context/AppContext';
import type { HistoryItem, HistoryTotals, ImpactSummary } from '../types';
import { useApiErrorHandler } from '../utils/useApiErrorHandler';

function computeStats(items: HistoryItem[], totals?: HistoryTotals) {
  const plansMade =
    typeof totals?.plans_made === 'number'
      ? totals.plans_made
      : items.filter((item) => Boolean(item.plan_id || item.idea_title || item.title)).length ||
        items.length;

  const co2SavedKg =
    typeof totals?.co2e_saved_kg === 'number'
      ? totals.co2e_saved_kg
      : items.reduce((sum, item) => sum + (item.co2e_saved_kg ?? 0), 0);

  const maxSpentInr =
    typeof totals?.max_spent_inr === 'number'
      ? totals.max_spent_inr
      : typeof totals?.rs_max_spent === 'number'
        ? totals.rs_max_spent
        : items.reduce((maxVal, item) => Math.max(maxVal, item.cost_hi ?? 0), 0);

  return {
    plansMade,
    co2SavedKg,
    maxSpentInr,
  };
}

function formatDate(raw: string): string {
  if (!raw) return '';
  const date = new Date(raw);
  if (Number.isNaN(date.getTime())) return raw;
  return date.toLocaleDateString(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

/** History page displaying past analyzed items/plans, three stat tiles, and the Impact summary line. */
export function History() {
  const { sessionId } = useAppState();
  const handleApiError = useApiErrorHandler();

  const [items, setItems] = useState<HistoryItem[]>([]);
  const [totals, setTotals] = useState<HistoryTotals | undefined>(undefined);
  const [impact, setImpact] = useState<ImpactSummary | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([getHistory(sessionId), getImpact(sessionId).catch(() => null)])
      .then(([historyRes, impactRes]) => {
        if (!active) return;
        setItems(historyRes.items || []);
        setTotals(historyRes.totals);
        setImpact(impactRes);
        setErrorInfo(null);
      })
      .catch((err) => {
        if (active) {
          setErrorInfo(handleApiError(err, 'Unable to load history.'));
        }
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
    };
  }, [sessionId, handleApiError]);

  function handleRetry() {
    setIsLoading(true);
    setErrorInfo(null);
    Promise.all([getHistory(sessionId), getImpact(sessionId).catch(() => null)])
      .then(([historyRes, impactRes]) => {
        setItems(historyRes.items || []);
        setTotals(historyRes.totals);
        setImpact(impactRes);
      })
      .catch((err) => {
        setErrorInfo(handleApiError(err, 'Unable to load history.'));
      })
      .finally(() => {
        setIsLoading(false);
      });
  }

  const stats = computeStats(items, totals);

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          Session History
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          Your past inspected items, DIY plans, and total environmental impact.
        </p>
      </div>

      {/* Three stat tiles */}
      <section aria-label="Impact summary" className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">
            Plans made
          </p>
          <p className="mt-1 text-3xl font-extrabold text-stone-900">{stats.plansMade}</p>
        </div>

        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wide text-emerald-800">
            kg CO2e saved
          </p>
          <p className="mt-1 text-3xl font-extrabold text-emerald-950">
            {stats.co2SavedKg.toFixed(1)}
          </p>
        </div>

        <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">
            Rs max spent
          </p>
          <p className="mt-1 text-3xl font-extrabold text-stone-900">
            Rs. {Math.round(stats.maxSpentInr)}
          </p>
        </div>
      </section>

      {/* Phase 2 Impact summary line */}
      {impact && (
        <section
          aria-label="Impact summary line"
          className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-emerald-200 bg-emerald-50/70 px-4 py-3 text-sm text-emerald-950"
        >
          <p>
            <span className="font-bold">Impact:</span> {impact.plans_made} plans made ·{' '}
            {impact.donated} donated · {impact.sold} sold · {impact.recycled} recycled ·{' '}
            {impact.co2e_saved_kg_total.toFixed(1)} kg CO2e saved · Rs.{' '}
            {Math.round(impact.inr_value_total)} recovered
          </p>
          <Link
            to="/impact"
            className="text-xs font-bold text-emerald-800 underline hover:text-emerald-950"
          >
            View Impact →
          </Link>
        </section>
      )}

      {errorInfo && (
        <ErrorState
          title={errorInfo.title}
          message={errorInfo.message}
          kind={errorInfo.kind}
          onRetry={handleRetry}
        />
      )}

      {/* History list */}
      <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-bold text-stone-900">Recent items &amp; plans</h2>

        {isLoading ? (
          <div className="mt-4 space-y-3">
            {[1, 2].map((n) => (
              <div key={n} className="h-20 animate-pulse rounded-xl bg-stone-100" />
            ))}
          </div>
        ) : items.length === 0 ? (
          <div className="mt-4 space-y-4">
            <p className="text-sm text-stone-600">
              No saved items or plans for this session yet. Upload a photo to start your first
              upcycling project.
            </p>
            <Link
              to="/"
              className="inline-flex min-h-[44px] items-center rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800"
            >
              Upload an Item
            </Link>
          </div>
        ) : (
          <ul className="mt-4 space-y-3">
            {items.map((entry, idx) => {
              const heading =
                entry.idea_title ||
                entry.title ||
                entry.condition?.object ||
                entry.object ||
                `Item ${idx + 1}`;
              const subheading =
                entry.condition?.object && heading !== entry.condition.object
                  ? `From: ${entry.condition.object}`
                  : entry.condition?.category || '';

              return (
                <li
                  key={entry.id || `${heading}-${idx}`}
                  className="flex flex-col justify-between gap-2 rounded-xl border border-stone-200 bg-stone-50 p-4 sm:flex-row sm:items-center"
                >
                  <div>
                    <p className="font-bold capitalize text-stone-900">{heading}</p>
                    {subheading && (
                      <p className="text-xs capitalize text-stone-600">{subheading}</p>
                    )}
                    {entry.created_at && (
                      <p className="mt-1 text-xs text-stone-500">
                        {formatDate(entry.created_at)}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-2 text-xs font-semibold">
                    {typeof entry.cost_hi === 'number' && (
                      <span className="rounded-lg border border-stone-200 bg-white px-2.5 py-1 text-stone-800">
                        {typeof entry.cost_lo === 'number' && entry.cost_lo !== entry.cost_hi
                          ? `Rs. ${Math.round(entry.cost_lo)} – ${Math.round(entry.cost_hi)}`
                          : `Rs. ${Math.round(entry.cost_hi)}`}
                      </span>
                    )}
                    {typeof entry.co2e_saved_kg === 'number' && (
                      <span className="rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-emerald-900">
                        {entry.co2e_saved_kg.toFixed(1)} kg CO2e
                      </span>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
