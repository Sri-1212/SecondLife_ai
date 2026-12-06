import { useEffect, useState } from 'react';
import { getImpact, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { useAppState } from '../context/AppContext';
import type { ImpactSummary } from '../types';

/** Personal impact summary page showing circular actions, CO2e saved, and INR value. */
export function Impact() {
  const { sessionId } = useAppState();
  const [impact, setImpact] = useState<ImpactSummary | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);

  useEffect(() => {
    let active = true;
    getImpact(sessionId)
      .then((res) => {
        if (active) setImpact(res);
      })
      .catch((err) => {
        if (active) setErrorInfo(toFriendlyError(err, 'Unable to load impact summary.'));
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [sessionId]);

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          Your Impact
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          Combined DIY plans, donations, resales, and recycling impact.
        </p>
      </div>

      {errorInfo && (
        <ErrorState title={errorInfo.title} message={errorInfo.message} kind={errorInfo.kind} />
      )}

      {isLoading ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {[1, 2, 3].map((n) => (
            <div key={n} className="h-24 animate-pulse rounded-2xl bg-stone-200" />
          ))}
        </div>
      ) : (
        <section className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 shadow-sm">
            <p className="text-xs font-semibold uppercase tracking-wide text-emerald-800">
              CO2e Saved
            </p>
            <p className="mt-1 text-2xl font-extrabold text-emerald-950">
              {(impact?.co2e_saved_kg_total ?? 0).toFixed(1)} kg
            </p>
          </div>
          <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">
              INR Value
            </p>
            <p className="mt-1 text-2xl font-extrabold text-stone-900">
              Rs. {Math.round(impact?.inr_value_total ?? 0)}
            </p>
          </div>
          <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">
              Plans Made
            </p>
            <p className="mt-1 text-2xl font-extrabold text-stone-900">
              {impact?.plans_made ?? 0}
            </p>
          </div>
          <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">
              Donated
            </p>
            <p className="mt-1 text-2xl font-extrabold text-stone-900">{impact?.donated ?? 0}</p>
          </div>
          <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">Sold</p>
            <p className="mt-1 text-2xl font-extrabold text-stone-900">{impact?.sold ?? 0}</p>
          </div>
          <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">
              Recycled
            </p>
            <p className="mt-1 text-2xl font-extrabold text-stone-900">{impact?.recycled ?? 0}</p>
          </div>
        </section>
      )}
    </div>
  );
}
